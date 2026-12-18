"""Chart of accounts: seeding the school template and managing accounts."""
import re

from django.db import transaction
from django.db.models import Sum

from apps.accounting.domain.chart_template import CHART_TEMPLATE, TemplateKind
from apps.accounting.domain.numbering import (
    CATEGORY_TYPE,
    AccountCategory,
    next_free_number,
    validate_number_for_category,
)
from apps.accounting.models import ChartAccount, LedgerEntry, PostingAccountMapping

from . import mapping_service
from .errors import AccountingError
from .tenant_guard import require_tenant_context


def template_preview() -> list[dict]:
    """The template as data, for display. Never touches the database."""
    return [
        {
            "code": a.code,
            "account_number": a.number,
            "name": a.name,
            "type": a.type,
            "category": a.category.value,
            "kind": a.kind.value,
            "parent_code": a.parent_code,
            "note": a.note,
        }
        for a in CHART_TEMPLATE
    ]


@transaction.atomic
def seed_default_chart(*, organization, actor=None, include_optional: bool = False) -> list[ChartAccount]:
    """Adds the school template's accounts that the organization does not
    have yet (matched on code), then fills in any missing default posting
    mappings. Idempotent: running it twice creates nothing the second time,
    and it never edits or removes an account the school already has. If a
    template number is already taken by a different account, the new account
    takes the next free number in its category instead."""
    require_tenant_context(organization)
    existing = {a.code: a for a in ChartAccount.all_tenants.filter(organization=organization)}
    taken = {a.account_number for a in existing.values()}
    created: list[ChartAccount] = []
    for template in CHART_TEMPLATE:
        if template.kind == TemplateKind.OPTIONAL and not include_optional:
            continue
        if template.code in existing:
            continue
        parent = existing.get(template.parent_code) if template.parent_code else None
        number = template.number
        if number in taken:
            number = next_free_number(template.category, taken)
        account = ChartAccount.all_tenants.create(
            organization=organization,
            parent=parent,
            level=(parent.level + 1) if parent else 1,
            is_posting=template.is_posting,
            code=template.code,
            account_number=number,
            category=template.category.value,
            name=template.name,
            type=template.type,
            is_system=template.kind != TemplateKind.OPTIONAL,
            created_by=actor,
            updated_by=actor,
        )
        existing[account.code] = account
        taken.add(number)
        created.append(account)
    mapping_service.ensure_default_mappings(organization=organization, actor=actor)
    return created


def _unique_code(organization, name: str) -> str:
    base = "custom_" + (re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "account")
    base = base[:50]
    taken = set(
        ChartAccount.all_tenants.filter(organization=organization, code__startswith=base).values_list(
            "code", flat=True
        )
    )
    if base not in taken:
        return base
    suffix = 2
    while f"{base}_{suffix}" in taken:
        suffix += 1
    return f"{base}_{suffix}"


@transaction.atomic
def create_account(
    *,
    organization,
    name: str,
    category: str,
    account_number: str | None = None,
    parent: ChartAccount | None = None,
    is_posting: bool = True,
    actor=None,
) -> ChartAccount:
    require_tenant_context(organization)
    name = name.strip()
    if not name:
        raise AccountingError("an account needs a name")
    try:
        category_enum = AccountCategory(category)
    except ValueError as exc:
        raise AccountingError(f"unknown account category: {category}") from exc
    account_type = CATEGORY_TYPE[category_enum]

    taken = set(
        ChartAccount.all_tenants.filter(organization=organization).values_list("account_number", flat=True)
    )
    if account_number is None:
        number = next_free_number(category_enum, taken)
    else:
        try:
            validate_number_for_category(account_number, category_enum)
        except ValueError as exc:
            raise AccountingError(str(exc)) from exc
        if account_number in taken:
            raise AccountingError(f"account number {account_number} is already in use")
        number = account_number

    level = 1
    if parent is not None:
        if parent.organization_id != organization.id:
            raise AccountingError("parent account not found")
        if parent.is_posting:
            raise AccountingError("only a header account can have child accounts")
        if parent.type != account_type:
            raise AccountingError("a child account must have the same type as its parent")
        level = parent.level + 1

    return ChartAccount.all_tenants.create(
        organization=organization,
        parent=parent,
        level=level,
        is_posting=is_posting,
        code=_unique_code(organization, name),
        account_number=number,
        category=category_enum.value,
        name=name,
        type=account_type,
        is_system=False,
        created_by=actor,
        updated_by=actor,
    )


def account_balance_minor(account: ChartAccount) -> int:
    """Debits minus credits across all of the account's lines."""
    totals = LedgerEntry.all_tenants.filter(account=account).aggregate(
        debit=Sum("debit_minor"), credit=Sum("credit_minor")
    )
    return (totals["debit"] or 0) - (totals["credit"] or 0)


@transaction.atomic
def update_account(
    *,
    account: ChartAccount,
    name: str | None = None,
    account_number: str | None = None,
    is_active: bool | None = None,
    actor=None,
) -> ChartAccount:
    """Renames, renumbers or (de)activates an account. The code never
    changes. An account cannot be deactivated while it still has a balance
    or a posting role pointing at it."""
    require_tenant_context(account.organization)
    fields = []
    if name is not None:
        name = name.strip()
        if not name:
            raise AccountingError("an account needs a name")
        account.name = name
        fields.append("name")
    if account_number is not None and account_number != account.account_number:
        try:
            validate_number_for_category(account_number, AccountCategory(account.category))
        except ValueError as exc:
            raise AccountingError(str(exc)) from exc
        clash = (
            ChartAccount.all_tenants.filter(organization=account.organization, account_number=account_number)
            .exclude(pk=account.pk)
            .exists()
        )
        if clash:
            raise AccountingError(f"account number {account_number} is already in use")
        account.account_number = account_number
        fields.append("account_number")
    if is_active is not None and is_active != account.is_active:
        if not is_active:
            if PostingAccountMapping.all_tenants.filter(account=account).exists():
                raise AccountingError("this account is mapped to a posting role; remap the role first")
            if account_balance_minor(account) != 0:
                raise AccountingError("an account with a balance cannot be deactivated")
        account.is_active = is_active
        fields.append("is_active")
    if fields:
        account.updated_by = actor
        account.save(update_fields=[*fields, "updated_by", "updated_at"])
    return account
