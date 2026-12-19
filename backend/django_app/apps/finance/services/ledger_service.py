"""Posts finance events to the accounting ledger (apps.accounting).

Finance no longer writes its own ledger rows: every invoice, payment and
refund becomes one balanced journal through accounting's posting_service, so
period locks, role-to-account mappings, the trial balance and the database
append-only/balance guards all apply. Posting happens inside the caller's
transaction; nothing here opens its own atomic() block, because a ledger post
is never meaningful without the invoice/payment/refund write that causes it.

The old `finance_ledger_entry` table and `/ledger-entries` endpoint are kept
as read-only history of what was posted before this cutover; nothing writes
to them any more. Invoices issued before the cutover have no journal in the
new ledger, so payments or refunds against them post only their own side.
"""
from django.db import transaction
from django.utils import timezone

from apps.accounting.domain.school_postings import (
    FeeInvoiceItem,
    build_fee_invoice_postings,
    build_fee_payment_postings,
    build_fee_refund_postings,
)
from apps.accounting.models import ChartAccount, JournalEntry, JournalSource
from apps.accounting.services import chart_service, mapping_service, posting_service
from apps.accounting.services.errors import AccountingError
from apps.tenancy.models import Organization

from .exceptions import LedgerPostingError

ROLE_RECEIVABLE = "FEES_RECEIVABLE"
ROLE_REVENUE = "TUITION_REVENUE"
ROLE_CASH = "CASH_ON_HAND"
ROLE_BANK = "BANK_DEFAULT"
ROLE_CREDITS = "STUDENT_CREDITS"
ROLE_DISCOUNTS = "DISCOUNTS_SCHOLARSHIPS"

EVENT_INVOICE_ISSUED = "invoice.issued"
EVENT_INVOICE_CANCELLED = "invoice.cancelled"
EVENT_PAYMENT_RECORDED = "payment.recorded"
EVENT_REFUND_COMPLETED = "refund.completed"


def _code(organization, role: str) -> str:
    return mapping_service.resolve_role_account(organization=organization, role=role).code


def _ensure_books(organization, actor) -> None:
    """A school's first finance posting sets up its chart of accounts. Two
    simultaneous first postings would both try to seed, so the check repeats
    under a lock on the organization row; once the chart exists this is a
    single cheap query."""
    if ChartAccount.all_tenants.filter(organization=organization).exists():
        return
    with transaction.atomic():
        Organization.objects.select_for_update().get(pk=organization.pk)
        if not ChartAccount.all_tenants.filter(organization=organization).exists():
            chart_service.seed_default_chart(organization=organization, actor=actor)


def _cash_role(method: str) -> str:
    return ROLE_CASH if method == "cash" else ROLE_BANK


def _post(*, organization, actor, entry_date, source_type, source_id, source_event, description, lines):
    try:
        return posting_service.post_journal(
            organization=organization,
            entry_date=entry_date,
            source_type=source_type,
            source_id=source_id,
            source_event=source_event,
            description=description,
            lines=lines,
            actor=actor,
        )
    except AccountingError as exc:
        raise LedgerPostingError(str(exc)) from exc


def post_invoice_issued(*, invoice, actor) -> JournalEntry:
    _ensure_books(invoice.organization, actor)
    # The invoice total is net of line discounts. Revenue is booked at the
    # gross price and the discounts as their own debit, so a school can see
    # what it gave away. Only the discount_amount_minor stored on each live
    # line is used; nothing is recomputed here.
    discount_total = sum(
        line.discount_amount_minor for line in invoice.lines.filter(deleted_at__isnull=True)
    )
    revenue_account = _code(invoice.organization, ROLE_REVENUE)
    try:
        lines = build_fee_invoice_postings(
            receivable_account=_code(invoice.organization, ROLE_RECEIVABLE),
            items=[FeeInvoiceItem(revenue_account, invoice.total_minor + discount_total)],
            school_id=invoice.school_id,
            description=f"Invoice {invoice.invoice_number} issued",
            discount_account=_code(invoice.organization, ROLE_DISCOUNTS) if discount_total else None,
            discount_minor=discount_total,
        )
    except ValueError as exc:  # builder refuses a malformed total rather than posting it
        raise LedgerPostingError(str(exc)) from exc
    return _post(
        organization=invoice.organization, actor=actor, entry_date=timezone.localdate(),
        source_type=JournalSource.FEE_INVOICE, source_id=invoice.public_id,
        source_event=EVENT_INVOICE_ISSUED, description=f"Invoice {invoice.invoice_number} issued",
        lines=lines,
    )


def post_invoice_cancelled(*, invoice, actor) -> JournalEntry | None:
    """Reverses the issue journal. Returns None for an invoice issued before
    the cutover, which has no journal in this ledger to reverse."""
    issued = JournalEntry.all_tenants.filter(
        organization=invoice.organization,
        source_type=JournalSource.FEE_INVOICE,
        source_id=invoice.public_id,
        source_event=EVENT_INVOICE_ISSUED,
    ).first()
    if issued is None:
        return None
    try:
        return posting_service.reverse_journal(
            organization=invoice.organization,
            journal=issued,
            reversal_date=timezone.localdate(),
            reason=f"Invoice {invoice.invoice_number} cancelled",
            actor=actor,
        )
    except AccountingError as exc:
        raise LedgerPostingError(str(exc)) from exc


def post_payment(*, payment, invoice, actor) -> JournalEntry:
    _ensure_books(payment.organization, actor)
    lines = build_fee_payment_postings(
        cash_account=_code(payment.organization, _cash_role(payment.method)),
        receivable_account=_code(payment.organization, ROLE_RECEIVABLE),
        student_credits_account=_code(payment.organization, ROLE_CREDITS),
        applied_minor=payment.amount_minor,
        school_id=payment.school_id,
        description=f"Payment {payment.reference} against invoice {invoice.invoice_number}",
    )
    return _post(
        organization=payment.organization, actor=actor, entry_date=payment.paid_at.date(),
        source_type=JournalSource.FEE_PAYMENT, source_id=payment.public_id,
        source_event=EVENT_PAYMENT_RECORDED,
        description=f"Payment {payment.reference} against invoice {invoice.invoice_number}",
        lines=lines,
    )


def post_refund(*, refund, payment, actor) -> JournalEntry:
    _ensure_books(refund.organization, actor)
    lines = build_fee_refund_postings(
        cash_account=_code(refund.organization, _cash_role(payment.method)),
        receivable_account=_code(refund.organization, ROLE_RECEIVABLE),
        amount_minor=refund.amount_minor,
        school_id=refund.school_id,
        description=f"Refund against payment {payment.reference}",
    )
    return _post(
        organization=refund.organization, actor=actor, entry_date=refund.processed_at.date(),
        source_type=JournalSource.FEE_REFUND, source_id=refund.public_id,
        source_event=EVENT_REFUND_COMPLETED, description=f"Refund against payment {payment.reference}",
        lines=lines,
    )
