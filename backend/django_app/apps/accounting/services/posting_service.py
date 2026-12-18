"""The posting engine: the one place a journal header and its ledger lines
are written together. Ported from Plutus (app/services/posting.py).

Every writer goes through post_journal(): manual journals, fee invoices and
payments, gateway settlements, payroll imports. Nothing else inserts into
the ledger tables, so the checks below cannot be skipped:

  balanced -> period open -> accounts exist, active and postable
  -> dimensions belong to this organization -> not already posted

and the database repeats the balance, append-only and tenancy checks in
triggers (migration 0002) as a backstop.

Services take an explicit `organization` and also require the request's
tenant context to match it (see tenant_guard), so the Python and RLS views
of "whose books" can never disagree.
"""
from collections.abc import Iterable
from datetime import date

from django.db import IntegrityError, transaction

from apps.accounting.domain.posting_rules import PostingLine, assert_balanced, mirror_postings
from apps.accounting.models import ChartAccount, JournalEntry, JournalSource, LedgerEntry
from apps.schools.models import Department, School

from . import period_service
from .errors import AccountingError, DuplicatePostingError
from .tenant_guard import require_tenant_context

_DESCRIPTION_MAX = 500


def _truncate(text: str) -> str:
    return text if len(text) <= _DESCRIPTION_MAX else text[: _DESCRIPTION_MAX - 1] + "…"


def _check_balanced(lines: tuple[PostingLine, ...]) -> None:
    try:
        assert_balanced(lines)
    except ValueError as exc:
        raise AccountingError(str(exc)) from exc


def _resolve_accounts(organization, lines: tuple[PostingLine, ...]) -> dict[str, ChartAccount]:
    wanted = {line.account for line in lines}
    found = {
        a.code: a for a in ChartAccount.all_tenants.filter(organization=organization, code__in=wanted)
    }
    for code in sorted(wanted):
        account = found.get(code)
        if account is None:
            raise AccountingError(f"unknown account code: {code}")
        if not account.is_active:
            raise AccountingError(f"account {code} is inactive and cannot be posted to")
        if not account.is_posting:
            raise AccountingError(f"account {code} is a header account and cannot receive journal lines")
    return found


def _resolve_dimensions(organization, lines: tuple[PostingLine, ...]) -> list[tuple[int | None, int | None]]:
    """Returns (school_id, department_id) per line. A department with no
    school implies the department's school; a department that belongs to a
    different school than the one given is an error."""
    school_ids = {line.school_id for line in lines if line.school_id is not None}
    department_ids = {line.department_id for line in lines if line.department_id is not None}
    valid_schools = set(
        School.all_tenants.filter(organization=organization, id__in=school_ids).values_list("id", flat=True)
    )
    if school_ids - valid_schools:
        raise AccountingError("school not found")
    department_school = dict(
        Department.all_tenants.filter(organization=organization, id__in=department_ids).values_list(
            "id", "school_id"
        )
    )
    if department_ids - set(department_school):
        raise AccountingError("department not found")
    resolved = []
    for line in lines:
        school_id, department_id = line.school_id, line.department_id
        if department_id is not None:
            if school_id is None:
                school_id = department_school[department_id]
            elif department_school[department_id] != school_id:
                raise AccountingError("a department does not belong to the school on the same line")
        resolved.append((school_id, department_id))
    return resolved


def _write_lines(organization, header: JournalEntry, accounts_and_lines, dimensions) -> None:
    LedgerEntry.all_tenants.bulk_create(
        [
            LedgerEntry(
                organization=organization,
                journal=header,
                account=account,
                school_id=school_id,
                department_id=department_id,
                debit_minor=line.debit_minor,
                credit_minor=line.credit_minor,
                description=_truncate(line.description or header.description),
            )
            for (account, line), (school_id, department_id) in zip(accounts_and_lines, dimensions)
        ]
    )


@transaction.atomic
def post_journal(
    *,
    organization,
    entry_date: date,
    source_type: str,
    source_event: str,
    description: str,
    lines: Iterable[PostingLine],
    source_id=None,
    reference: str = "",
    actor=None,
) -> JournalEntry:
    """Writes one journal header and its lines in the caller's transaction.
    Raises AccountingError (or a subclass) before writing anything if the
    lines do not balance, the date is in a locked period, an account is
    unknown, inactive or a header, a school or department is not this
    organization's, or this (source_type, source_id, source_event) has
    already been posted."""
    require_tenant_context(organization)
    if source_type not in JournalSource.values:
        raise AccountingError(f"unknown journal source type: {source_type}")
    if not description.strip():
        raise AccountingError("a journal entry needs a description")
    materialised = tuple(lines)
    _check_balanced(materialised)
    period_service.require_open_period(organization=organization, entry_date=entry_date)
    accounts = _resolve_accounts(organization, materialised)
    dimensions = _resolve_dimensions(organization, materialised)

    if source_id is not None:
        existing = JournalEntry.all_tenants.filter(
            organization=organization, source_type=source_type, source_id=source_id, source_event=source_event
        ).first()
        if existing is not None:
            raise DuplicatePostingError(
                f"{source_event} has already been posted for this {source_type}", journal=existing
            )

    try:
        with transaction.atomic():  # savepoint: a lost race must not poison the caller's transaction
            header = JournalEntry.all_tenants.create(
                organization=organization,
                entry_date=entry_date,
                source_type=source_type,
                source_id=source_id,
                source_event=source_event,
                reference=reference,
                description=_truncate(description.strip()),
                currency_code=organization.currency_code,
                created_by=actor,
            )
    except IntegrityError as exc:
        existing = JournalEntry.all_tenants.filter(
            organization=organization, source_type=source_type, source_id=source_id, source_event=source_event
        ).first()
        if existing is None:
            raise
        raise DuplicatePostingError(
            f"{source_event} has already been posted for this {source_type}", journal=existing
        ) from exc

    _write_lines(organization, header, [(accounts[line.account], line) for line in materialised], dimensions)
    return header


@transaction.atomic
def reverse_journal(
    *, organization, journal: JournalEntry, reversal_date: date, reason: str, actor=None
) -> JournalEntry:
    """Posts the correcting entry for one journal: every line mirrored with
    debit and credit swapped, linked back through `reversal_of`. The original
    is never edited. A journal can be reversed once (the one-to-one is the
    backstop for the check here) and a reversal cannot itself be reversed:
    post a fresh entry instead.

    The mirrored lines are not checked against the chart's active flags:
    reversing a posting that was accepted must stay possible even if one of
    its accounts has since been deactivated."""
    require_tenant_context(organization)
    reason = (reason or "").strip()
    if not reason:
        raise AccountingError("a reason is required to reverse a journal")
    period_service.require_open_period(organization=organization, entry_date=reversal_date)

    original = JournalEntry.all_tenants.select_for_update().get(pk=journal.pk, organization=organization)
    if original.reversal_of_id is not None:
        raise AccountingError("a reversal cannot itself be reversed")
    if JournalEntry.all_tenants.filter(reversal_of=original).exists():
        raise AccountingError("this journal has already been reversed")

    original_lines = list(
        LedgerEntry.all_tenants.filter(journal=original).select_related("account").order_by("id")
    )
    mirrored = mirror_postings(
        PostingLine(
            account=entry.account.code,
            debit_minor=entry.debit_minor,
            credit_minor=entry.credit_minor,
            description=entry.description,
            school_id=entry.school_id,
            department_id=entry.department_id,
        )
        for entry in original_lines
    )
    _check_balanced(mirrored)

    header = JournalEntry.all_tenants.create(
        organization=organization,
        entry_date=reversal_date,
        source_type=JournalSource.REVERSAL,
        source_id=None,
        source_event="journal.reversed",
        description=_truncate(f"Reversal of: {original.description}"),
        currency_code=original.currency_code,
        reversal_of=original,
        reversal_reason=_truncate(reason),
        created_by=actor,
    )
    _write_lines(
        organization,
        header,
        [(entry.account, line) for entry, line in zip(original_lines, mirrored)],
        [(entry.school_id, entry.department_id) for entry in original_lines],
    )
    return header
