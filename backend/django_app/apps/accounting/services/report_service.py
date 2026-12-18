"""Read-side reports over the ledger: trial balance and account ledger.
Ported from Plutus (general_ledger.trial_balance / account_ledger). Reports
filter on the journal's accounting date (`entry_date`), not `created_at`.

Sign convention: balance_minor = debits - credits, so assets and expenses
normally read positive and liabilities, equity and revenue normally read
negative. Presentation (flipping the sign per account type) is the client's
job; the numbers here stay unambiguous."""
from dataclasses import dataclass
from datetime import date

from django.db.models import Sum

from apps.accounting.models import ChartAccount, LedgerEntry

TYPE_ORDER = {"asset": 0, "liability": 1, "equity": 2, "revenue": 3, "expense": 4}


@dataclass(frozen=True)
class TrialBalanceRow:
    account_id: int
    account_public_id: str
    code: str
    account_number: str
    name: str
    type: str
    debit_minor: int
    credit_minor: int

    @property
    def balance_minor(self) -> int:
        return self.debit_minor - self.credit_minor


@dataclass(frozen=True)
class TrialBalance:
    as_of: date | None
    rows: list[TrialBalanceRow]
    total_debit_minor: int
    total_credit_minor: int

    @property
    def is_balanced(self) -> bool:
        return self.total_debit_minor == self.total_credit_minor


def trial_balance(*, organization, as_of: date | None = None, school_id: int | None = None) -> TrialBalance:
    """Debits and credits per account that has activity, up to and including
    `as_of` (everything when None), optionally for one school."""
    lines = LedgerEntry.all_tenants.filter(organization=organization)
    if as_of is not None:
        lines = lines.filter(journal__entry_date__lte=as_of)
    if school_id is not None:
        lines = lines.filter(school_id=school_id)
    grouped = lines.values(
        "account_id",
        "account__public_id",
        "account__code",
        "account__account_number",
        "account__name",
        "account__type",
    ).annotate(debit=Sum("debit_minor"), credit=Sum("credit_minor"))
    rows = [
        TrialBalanceRow(
            account_id=g["account_id"],
            account_public_id=str(g["account__public_id"]),
            code=g["account__code"],
            account_number=g["account__account_number"],
            name=g["account__name"],
            type=g["account__type"],
            debit_minor=g["debit"] or 0,
            credit_minor=g["credit"] or 0,
        )
        for g in grouped
    ]
    rows.sort(key=lambda r: (TYPE_ORDER[r.type], r.account_number))
    return TrialBalance(
        as_of=as_of,
        rows=rows,
        total_debit_minor=sum(r.debit_minor for r in rows),
        total_credit_minor=sum(r.credit_minor for r in rows),
    )


def account_ledger(
    *, account: ChartAccount, date_from: date | None = None, date_to: date | None = None
) -> dict:
    """One account's lines in accounting-date order with a running balance,
    and the opening balance carried in from before `date_from`."""
    base = LedgerEntry.all_tenants.filter(account=account)
    opening = 0
    if date_from is not None:
        before = base.filter(journal__entry_date__lt=date_from).aggregate(
            debit=Sum("debit_minor"), credit=Sum("credit_minor")
        )
        opening = (before["debit"] or 0) - (before["credit"] or 0)
        base = base.filter(journal__entry_date__gte=date_from)
    if date_to is not None:
        base = base.filter(journal__entry_date__lte=date_to)

    running = opening
    entries = []
    for line in base.select_related("journal").order_by("journal__entry_date", "journal_id", "id"):
        running += line.debit_minor - line.credit_minor
        entries.append(
            {
                "journal_public_id": str(line.journal.public_id),
                "entry_date": line.journal.entry_date,
                "reference": line.journal.reference,
                "description": line.description or line.journal.description,
                "debit_minor": line.debit_minor,
                "credit_minor": line.credit_minor,
                "balance_minor": running,
            }
        )
    return {"opening_balance_minor": opening, "closing_balance_minor": running, "entries": entries}
