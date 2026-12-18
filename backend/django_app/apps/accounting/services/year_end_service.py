"""Year-end close: zero the fiscal year's revenue and expense accounts into
retained earnings with one balanced journal.

Rules:
  * the organization must have accounting periods for the fiscal year, and
    the year's last period must still be open (the closing journal is dated
    on its last day and goes through the normal period check). Close the
    periods afterwards.
  * once per fiscal year: the (source_type, source_id, source_event) key is
    derived from the organization and year, so a second close is a duplicate.
  * balances are taken per account and per school/department, so a school's
    own retained earnings stay right in per-school reports.
  * income statements ignore year_end_close journals, so a year that has
    been closed still reports what it earned.

To redo a close, reverse the closing journal and post a correcting entry by
hand; the key stays used, on purpose, so a close can never silently happen
twice.
"""
import uuid

from django.db import transaction
from django.db.models import Sum

from apps.accounting.domain.posting_rules import PostingLine
from apps.accounting.models import AccountingPeriod, JournalEntry, JournalSource, LedgerEntry

from . import mapping_service, posting_service
from .errors import AccountingError
from .tenant_guard import require_tenant_context

EVENT = "fiscal_year.closed"
_NAMESPACE = uuid.UUID("6f1d2c7a-3b54-4e0f-9a8e-2f6c9b1d7a10")


def closing_source_id(organization, fiscal_year: int) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, f"{organization.public_id}:{fiscal_year}")


@transaction.atomic
def close_fiscal_year(*, organization, fiscal_year: int, actor=None) -> JournalEntry:
    require_tenant_context(organization)
    periods = list(
        AccountingPeriod.all_tenants.filter(organization=organization, fiscal_year=fiscal_year).order_by(
            "start_date"
        )
    )
    if not periods:
        raise AccountingError(f"fiscal year {fiscal_year} has no accounting periods")
    start, end = periods[0].start_date, periods[-1].end_date
    if periods[-1].status == AccountingPeriod.Status.CLOSED:
        raise AccountingError(
            "the last period of the fiscal year is already closed; "
            "post the year-end close before closing the periods"
        )

    retained = mapping_service.resolve_role_account(organization=organization, role="RETAINED_EARNINGS")

    grouped = (
        LedgerEntry.all_tenants.filter(
            organization=organization,
            journal__entry_date__gte=start,
            journal__entry_date__lte=end,
            account__type__in=("revenue", "expense"),
        )
        .exclude(journal__source_type=JournalSource.YEAR_END_CLOSE)
        .values("account__code", "school_id", "department_id", "account__type")
        .annotate(debit=Sum("debit_minor"), credit=Sum("credit_minor"))
        .order_by("account__code", "school_id", "department_id")
    )

    lines: list[PostingLine] = []
    net_by_dimension: dict[tuple, int] = {}  # credit-positive: revenue less expense
    for g in grouped:
        balance = (g["debit"] or 0) - (g["credit"] or 0)  # debit-positive
        if balance == 0:
            continue
        # Zero the account: a debit balance is cleared with a credit and vice versa.
        lines.append(
            PostingLine(
                account=g["account__code"],
                debit_minor=-balance if balance < 0 else 0,
                credit_minor=balance if balance > 0 else 0,
                description=f"Close {g['account__code']} to retained earnings",
                school_id=g["school_id"],
                department_id=g["department_id"],
            )
        )
        key = (g["school_id"], g["department_id"])
        net_by_dimension[key] = net_by_dimension.get(key, 0) - balance
    if not lines:
        raise AccountingError(f"fiscal year {fiscal_year} has no revenue or expense activity to close")

    for (school_id, department_id), net in sorted(net_by_dimension.items(), key=lambda kv: str(kv[0])):
        if net == 0:
            continue
        lines.append(
            PostingLine(
                account=retained.code,
                debit_minor=-net if net < 0 else 0,
                credit_minor=net if net > 0 else 0,
                description=f"Fiscal year {fiscal_year} result",
                school_id=school_id,
                department_id=department_id,
            )
        )

    return posting_service.post_journal(
        organization=organization,
        entry_date=end,
        source_type=JournalSource.YEAR_END_CLOSE,
        source_id=closing_source_id(organization, fiscal_year),
        source_event=EVENT,
        description=f"Year-end close for fiscal year {fiscal_year}",
        reference=f"FY{fiscal_year}-CLOSE",
        lines=lines,
        actor=actor,
    )

