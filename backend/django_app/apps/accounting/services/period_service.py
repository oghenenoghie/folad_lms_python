"""Accounting periods. Ported from Plutus (accounting_period_management).

Rule difference from Plutus: once an organization has defined any period, a
posting dated outside every defined period is refused. Plutus lets such a
posting through, which means a missing period silently bypasses the close
controls. Before any period exists, nothing is restricted, so a new school
can post an opening balance before it has set periods up."""
import calendar
from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.accounting.models import AccountingPeriod

from .errors import AccountingError, PeriodLockedError
from .tenant_guard import require_tenant_context


@transaction.atomic
def generate_periods(*, organization, fiscal_year: int, start_month: int = 1, actor=None) -> list[AccountingPeriod]:
    """Twelve monthly periods for `fiscal_year`, beginning in `start_month`
    of that calendar year (so start_month=9 gives Sep fiscal_year to Aug
    fiscal_year+1)."""
    require_tenant_context(organization)
    if not 1 <= start_month <= 12:
        raise AccountingError("start_month must be between 1 and 12")
    if AccountingPeriod.all_tenants.filter(organization=organization, fiscal_year=fiscal_year).exists():
        raise AccountingError(f"fiscal year {fiscal_year} already has accounting periods")
    periods = []
    for index in range(12):
        absolute_month = start_month - 1 + index
        year = fiscal_year + absolute_month // 12
        month = absolute_month % 12 + 1
        start = date(year, month, 1)
        end = date(year, month, calendar.monthrange(year, month)[1])
        if AccountingPeriod.all_tenants.filter(
            organization=organization, start_date__lte=end, end_date__gte=start
        ).exists():
            raise AccountingError("generated accounting periods overlap an existing period")
        periods.append(
            AccountingPeriod.all_tenants.create(
                organization=organization,
                fiscal_year=fiscal_year,
                period_number=index + 1,
                name=f"{year}-{month:02d}",
                start_date=start,
                end_date=end,
                created_by=actor,
                updated_by=actor,
            )
        )
    return periods


@transaction.atomic
def close_period(*, period: AccountingPeriod, actor) -> AccountingPeriod:
    require_tenant_context(period.organization)
    locked = AccountingPeriod.all_tenants.select_for_update().get(pk=period.pk)
    if locked.status == AccountingPeriod.Status.CLOSED:
        raise AccountingError("accounting period is already closed")
    locked.status = AccountingPeriod.Status.CLOSED
    locked.closed_at = timezone.now()
    locked.closed_by = actor
    locked.updated_by = actor
    locked.save(update_fields=["status", "closed_at", "closed_by", "updated_by", "updated_at"])
    return locked


@transaction.atomic
def reopen_period(*, period: AccountingPeriod, actor, reason: str) -> AccountingPeriod:
    require_tenant_context(period.organization)
    clean = (reason or "").strip()
    if len(clean) < 5:
        raise AccountingError("a reopening reason of at least 5 characters is required")
    locked = AccountingPeriod.all_tenants.select_for_update().get(pk=period.pk)
    if locked.status != AccountingPeriod.Status.CLOSED:
        raise AccountingError("only a closed accounting period can be reopened")
    locked.status = AccountingPeriod.Status.OPEN
    locked.reopened_at = timezone.now()
    locked.reopened_by = actor
    locked.reopen_reason = clean
    locked.updated_by = actor
    locked.save(
        update_fields=["status", "reopened_at", "reopened_by", "reopen_reason", "updated_by", "updated_at"]
    )
    return locked


def require_open_period(*, organization, entry_date: date) -> None:
    """Called at the bottom of every journal writer, so no caller can forget
    it."""
    periods = AccountingPeriod.all_tenants.filter(organization=organization)
    covering = periods.filter(start_date__lte=entry_date, end_date__gte=entry_date).first()
    if covering is not None:
        if covering.status == AccountingPeriod.Status.CLOSED:
            raise PeriodLockedError(f"{entry_date.isoformat()} is in closed accounting period {covering.name}")
        return
    if periods.exists():
        raise PeriodLockedError(
            f"{entry_date.isoformat()} is outside every defined accounting period; generate the period first"
        )
