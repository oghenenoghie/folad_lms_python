"""Maker-checker for manual journals.

submit_draft validates what can be validated up front (balance, accounts)
so approvers are not handed junk, but nothing touches the ledger. The
period, the chart and the dimensions are re-checked by post_journal at
approval, because they can change between submission and approval.
"""
from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.accounting.domain.posting_rules import PostingLine
from apps.accounting.models import JournalDraft, JournalEntry
from apps.schools.models import Department, School

from . import posting_service
from .errors import AccountingError
from .tenant_guard import require_tenant_context


def _to_posting_lines(organization, raw_lines) -> tuple[PostingLine, ...]:
    school_ids = {ln["school"] for ln in raw_lines if ln.get("school")}
    dept_ids = {ln["department"] for ln in raw_lines if ln.get("department")}
    schools = {
        str(pid): pk
        for pid, pk in School.all_tenants.filter(organization=organization, public_id__in=school_ids).values_list(
            "public_id", "id"
        )
    }
    depts = {
        str(pid): pk
        for pid, pk in Department.all_tenants.filter(
            organization=organization, public_id__in=dept_ids
        ).values_list("public_id", "id")
    }
    if {str(i) for i in school_ids} - set(schools):
        raise AccountingError("school not found")
    if {str(i) for i in dept_ids} - set(depts):
        raise AccountingError("department not found")
    return tuple(
        PostingLine(
            account=ln["account"],
            debit_minor=ln["debit_minor"],
            credit_minor=ln["credit_minor"],
            description=ln.get("description", ""),
            school_id=schools.get(str(ln["school"])) if ln.get("school") else None,
            department_id=depts.get(str(ln["department"])) if ln.get("department") else None,
        )
        for ln in raw_lines
    )


def _serialisable(raw_lines) -> list[dict]:
    return [
        {
            "account": ln["account"],
            "debit_minor": int(ln["debit_minor"]),
            "credit_minor": int(ln["credit_minor"]),
            "description": ln.get("description", ""),
            "school": str(ln["school"]) if ln.get("school") else None,
            "department": str(ln["department"]) if ln.get("department") else None,
        }
        for ln in raw_lines
    ]


@transaction.atomic
def submit_draft(
    *, organization, entry_date: date, source_type: str, description: str, reference: str, lines, actor
) -> JournalDraft:
    require_tenant_context(organization)
    if actor is None:
        raise AccountingError("a draft needs an author")
    if not description.strip():
        raise AccountingError("a journal entry needs a description")
    payload = _serialisable(lines)
    posting_lines = _to_posting_lines(organization, payload)
    posting_service._check_balanced(posting_lines)
    posting_service._resolve_accounts(organization, posting_lines)
    return JournalDraft.all_tenants.create(
        organization=organization,
        entry_date=entry_date,
        source_type=source_type,
        reference=reference,
        description=description.strip(),
        lines=payload,
        created_by=actor,
        updated_by=actor,
    )


def _locked_pending(organization, draft: JournalDraft) -> JournalDraft:
    locked = JournalDraft.all_tenants.select_for_update().get(pk=draft.pk, organization=organization)
    if locked.status != JournalDraft.Status.PENDING:
        raise AccountingError(f"this draft is already {locked.get_status_display().lower()}")
    return locked


@transaction.atomic
def approve_draft(*, organization, draft: JournalDraft, actor) -> JournalEntry:
    """Posts the draft as a real journal. The approver must be a different
    user from the author."""
    require_tenant_context(organization)
    locked = _locked_pending(organization, draft)
    if actor is None or locked.created_by_id is None or actor.pk == locked.created_by_id:
        raise AccountingError("a journal cannot be approved by the person who drafted it")
    posting_lines = _to_posting_lines(organization, locked.lines)
    journal = posting_service.post_journal(
        organization=organization,
        entry_date=locked.entry_date,
        source_type=locked.source_type,
        source_id=locked.public_id,
        source_event="journal_draft.approved",
        description=locked.description,
        reference=locked.reference,
        lines=posting_lines,
        actor=locked.created_by,
    )
    locked.status = JournalDraft.Status.APPROVED
    locked.decided_by = actor
    locked.decided_at = timezone.now()
    locked.journal = journal
    locked.updated_by = actor
    locked.save(update_fields=["status", "decided_by", "decided_at", "journal", "updated_by", "updated_at"])
    return journal


@transaction.atomic
def reject_draft(*, organization, draft: JournalDraft, actor, reason: str) -> JournalDraft:
    """Rejects a pending draft. The author may also withdraw their own."""
    require_tenant_context(organization)
    reason = (reason or "").strip()
    if not reason:
        raise AccountingError("a reason is required to reject a draft")
    locked = _locked_pending(organization, draft)
    locked.status = JournalDraft.Status.REJECTED
    locked.decided_by = actor
    locked.decided_at = timezone.now()
    locked.decision_note = reason[:500]
    locked.updated_by = actor
    locked.save(
        update_fields=["status", "decided_by", "decided_at", "decision_note", "updated_by", "updated_at"]
    )
    return locked
