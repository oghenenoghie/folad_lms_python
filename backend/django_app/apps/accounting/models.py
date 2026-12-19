"""Double-entry accounting core (see docs/ACCOUNTING.md).

Ported from Plutus's ledger design. The ledger tables (JournalEntry,
LedgerEntry) are append-only and balance-checked *in the database* by
triggers (migration 0002), not just in Python. Chart accounts, periods and
mappings are ordinary editable configuration.

Chart and ledger are scoped to the Organization (the tenant). `school` and
`department` are reporting dimensions on a ledger line, so one organization
running several schools keeps one chart but can report per school.

Money is integer minor units (kobo) in bigint columns, never Decimal/float.
"""

from django.conf import settings
from django.db import models

from apps.core.models import BaseModel, UUIDPublicIdModel
from apps.tenancy.managers import TenantManager


class AccountType(models.TextChoices):
    ASSET = "asset", "Asset"
    LIABILITY = "liability", "Liability"
    EQUITY = "equity", "Equity"
    REVENUE = "revenue", "Revenue"
    EXPENSE = "expense", "Expense"


class ChartAccount(BaseModel):
    """One line of the organization's chart of accounts. `code` is the
    immutable slug history is posted against; `account_number` is what
    accountants call it and may be edited."""

    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="children")
    level = models.PositiveSmallIntegerField(default=1)
    is_posting = models.BooleanField(default=True)
    code = models.CharField(max_length=64)
    account_number = models.CharField(max_length=20)
    category = models.CharField(max_length=32)
    name = models.CharField(max_length=255)
    type = models.CharField(max_length=16, choices=AccountType.choices)
    is_system = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    objects = TenantManager()
    all_tenants = models.Manager()

    class Meta:
        db_table = "accounting_chart_account"
        ordering = ["account_number"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "code"], name="uq_chart_account_org_code"),
            models.UniqueConstraint(
                fields=["organization", "account_number"], name="uq_chart_account_org_number"
            ),
            models.CheckConstraint(condition=models.Q(level__gte=1), name="ck_chart_account_level"),
        ]

    def __str__(self) -> str:
        return f"{self.account_number} {self.name}"


class AccountingPeriod(BaseModel):
    """A monthly accounting period with explicit close and reopen controls."""

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"

    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    fiscal_year = models.PositiveIntegerField()
    period_number = models.PositiveSmallIntegerField()
    name = models.CharField(max_length=80)
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopened_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reopen_reason = models.CharField(max_length=500, blank=True, default="")

    objects = TenantManager()
    all_tenants = models.Manager()

    class Meta:
        db_table = "accounting_period"
        ordering = ["fiscal_year", "period_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "fiscal_year", "period_number"], name="uq_accounting_period_number"
            ),
            models.CheckConstraint(
                condition=models.Q(period_number__gte=1, period_number__lte=12),
                name="ck_accounting_period_number",
            ),
            models.CheckConstraint(
                condition=models.Q(start_date__lte=models.F("end_date")), name="ck_accounting_period_dates"
            ),
        ]
        indexes = [models.Index(fields=["organization", "start_date", "end_date"], name="ix_acct_period_dates")]

    def __str__(self) -> str:
        return self.name


class PostingAccountMapping(BaseModel):
    """The organization's destination account for a posting role."""

    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    role = models.CharField(max_length=64)
    account = models.ForeignKey(ChartAccount, on_delete=models.PROTECT, related_name="role_mappings")

    objects = TenantManager()
    all_tenants = models.Manager()

    class Meta:
        db_table = "accounting_posting_mapping"
        constraints = [
            models.UniqueConstraint(fields=["organization", "role"], name="uq_posting_mapping_org_role")
        ]


class JournalSource(models.TextChoices):
    """What business event produced a journal. Declared up front; adding a
    value later still needs a state-only choices migration."""

    MANUAL = "manual", "Manual journal"
    OPENING_BALANCE = "opening_balance", "Opening balance"
    FEE_INVOICE = "fee_invoice", "Fee invoice"
    FEE_PAYMENT = "fee_payment", "Fee payment"
    FEE_REFUND = "fee_refund", "Fee refund"
    FEE_DISCOUNT = "fee_discount", "Discount or scholarship"
    YEAR_END_CLOSE = "year_end_close", "Year-end close"
    CREDIT_APPLICATION = "credit_application", "Student credit applied"
    BAD_DEBT_WRITEOFF = "bad_debt_writeoff", "Bad debt write-off"
    GATEWAY_SETTLEMENT = "gateway_settlement", "Payment gateway settlement"
    VENDOR_BILL = "vendor_bill", "Vendor bill"
    VENDOR_PAYMENT = "vendor_payment", "Vendor payment"
    PAYROLL = "payroll", "Payroll"
    FIXED_ASSET = "fixed_asset", "Fixed asset"
    REVERSAL = "reversal", "Reversal"


class JournalEntry(UUIDPublicIdModel):
    """Header for one balanced set of ledger lines. Append-only: a database
    trigger forbids UPDATE and DELETE. "Is this journal reversed?" is derived
    (does a journal exist whose `reversal_of` is this one), never a flag
    flipped on the header; the one-to-one makes a double reversal
    structurally impossible. The partial unique constraint makes posting the
    same business event twice impossible.

    `entry_date` is the accounting date; reports filter on it, not on
    `created_at`.
    """

    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    entry_date = models.DateField()
    source_type = models.CharField(max_length=32, choices=JournalSource.choices)
    # Polymorphic pointer at the originating document (fee invoice, payment,
    # ...). Deliberately no FK: it can point at several tables. The posting
    # service guards it with the uniqueness constraint below.
    source_id = models.UUIDField(null=True, blank=True)
    source_event = models.CharField(max_length=64)
    reference = models.CharField(max_length=255, blank=True, default="")
    description = models.CharField(max_length=500)
    currency_code = models.CharField(max_length=3, default="NGN")
    reversal_of = models.OneToOneField(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="reversed_by"
    )
    reversal_reason = models.CharField(max_length=500, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TenantManager()
    all_tenants = models.Manager()

    class Meta:
        db_table = "accounting_journal_entry"
        ordering = ["-entry_date", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(reversal_of__isnull=True) | ~models.Q(reversal_reason=""),
                name="ck_journal_reversal_has_reason",
            ),
            models.UniqueConstraint(
                fields=["organization", "source_type", "source_id", "source_event"],
                condition=models.Q(source_id__isnull=False),
                name="uq_journal_source_event",
            ),
        ]
        indexes = [models.Index(fields=["organization", "entry_date"], name="ix_journal_org_date")]


class LedgerEntry(UUIDPublicIdModel):
    """One debit or credit line. Append-only; a deferred database trigger
    rejects any transaction that leaves a journal unbalanced. `account` is a
    real foreign key (Plutus audit finding P3: ledger lines there were
    linked to accounts by free text and could name accounts that did not
    exist)."""

    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    journal = models.ForeignKey(JournalEntry, on_delete=models.PROTECT, related_name="lines")
    account = models.ForeignKey(ChartAccount, on_delete=models.PROTECT, related_name="ledger_lines")
    school = models.ForeignKey("schools.School", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    department = models.ForeignKey(
        "schools.Department", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    debit_minor = models.BigIntegerField(default=0)
    credit_minor = models.BigIntegerField(default=0)
    description = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    objects = TenantManager()
    all_tenants = models.Manager()

    class Meta:
        db_table = "accounting_ledger_entry"
        ordering = ["journal_id", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(debit_minor__gte=0, credit_minor__gte=0),
                name="ck_ledger_entry_nonnegative",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(debit_minor__gt=0, credit_minor=0)
                    | models.Q(credit_minor__gt=0, debit_minor=0)
                ),
                name="ck_ledger_entry_single_sided",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "account"], name="ix_ledger_org_account"),
        ]


class JournalDraft(BaseModel):
    """A manual journal waiting for a second person (maker-checker).

    The ledger is append-only, so a journal that might still be rejected
    cannot live there. It lives here, as editable-until-decided data, and
    only `draft_service.approve_draft` turns it into a real journal. The
    checker must not be the maker; that is enforced in the service and again
    by `ck_draft_checker_not_maker`. `lines` holds the validated payload:
    account codes plus school/department public ids, resolved again at
    approval so a draft cannot outlive the chart it was written against."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved and posted"
        REJECTED = "rejected", "Rejected or withdrawn"

    organization = models.ForeignKey("tenancy.Organization", on_delete=models.PROTECT, related_name="+")
    entry_date = models.DateField()
    source_type = models.CharField(max_length=32, choices=JournalSource.choices, default=JournalSource.MANUAL)
    reference = models.CharField(max_length=255, blank=True, default="")
    description = models.CharField(max_length=500)
    lines = models.JSONField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True, default="")
    journal = models.OneToOneField(
        JournalEntry, null=True, blank=True, on_delete=models.PROTECT, related_name="draft"
    )

    objects = TenantManager()
    all_tenants = models.Manager()

    class Meta:
        db_table = "accounting_journal_draft"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(status="approved")
                | (models.Q(journal__isnull=False) & models.Q(decided_by__isnull=False)),
                name="ck_draft_approved_has_journal",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="approved") | ~models.Q(decided_by=models.F("created_by")),
                name="ck_draft_checker_not_maker",
            ),
            models.CheckConstraint(
                condition=models.Q(status="pending") | models.Q(decided_at__isnull=False),
                name="ck_draft_decided_has_time",
            ),
        ]
        indexes = [models.Index(fields=["organization", "status"], name="ix_draft_org_status")]


__all__ = [
    "AccountType",
    "ChartAccount",
    "AccountingPeriod",
    "PostingAccountMapping",
    "JournalSource",
    "JournalEntry",
    "LedgerEntry",
    "JournalDraft",
]
