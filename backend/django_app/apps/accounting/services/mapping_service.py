"""Posting roles: stable names for "where this kind of money goes", mapped
per organization to a chart account. Ported from Plutus's
posting_account_mappings."""
from django.db import transaction

from apps.accounting.domain.chart_template import DEFAULT_ROLE_CODES, ROLE_ACCOUNT_TYPES
from apps.accounting.models import ChartAccount, PostingAccountMapping

from .errors import AccountingError, MappingMissingError
from .tenant_guard import require_tenant_context


def ensure_default_mappings(*, organization, actor=None) -> list[PostingAccountMapping]:
    """Creates a mapping for every default role whose default account exists
    and which has no mapping yet. Never overwrites a mapping a school set."""
    require_tenant_context(organization)
    existing = set(
        PostingAccountMapping.all_tenants.filter(organization=organization).values_list("role", flat=True)
    )
    accounts = {
        a.code: a
        for a in ChartAccount.all_tenants.filter(
            organization=organization, code__in=set(DEFAULT_ROLE_CODES.values())
        )
    }
    created = []
    for role, code in DEFAULT_ROLE_CODES.items():
        if role in existing or code not in accounts:
            continue
        created.append(
            PostingAccountMapping.all_tenants.create(
                organization=organization,
                role=role,
                account=accounts[code],
                created_by=actor,
                updated_by=actor,
            )
        )
    return created


def list_mappings(*, organization) -> list[dict]:
    """Every known role with its mapped account (or None)."""
    mapped = {
        m.role: m.account
        for m in PostingAccountMapping.all_tenants.filter(organization=organization).select_related("account")
    }
    return [
        {
            "role": role,
            "allowed_types": sorted(ROLE_ACCOUNT_TYPES[role]),
            "account": mapped.get(role),
        }
        for role in sorted(ROLE_ACCOUNT_TYPES)
    ]


@transaction.atomic
def update_mapping(*, organization, role: str, account: ChartAccount, actor=None) -> PostingAccountMapping:
    require_tenant_context(organization)
    if role not in ROLE_ACCOUNT_TYPES:
        raise AccountingError(f"unknown posting role: {role}")
    if account.organization_id != organization.id:
        raise AccountingError("account not found")
    if not account.is_active or not account.is_posting:
        raise AccountingError("a role must map to an active posting account")
    if account.type not in ROLE_ACCOUNT_TYPES[role]:
        allowed = ", ".join(sorted(ROLE_ACCOUNT_TYPES[role]))
        raise AccountingError(f"{role} must map to a {allowed} account, not {account.type}")
    mapping, created = PostingAccountMapping.all_tenants.get_or_create(
        organization=organization,
        role=role,
        defaults={"account": account, "created_by": actor, "updated_by": actor},
    )
    if not created:
        mapping.account = account
        mapping.updated_by = actor
        mapping.save(update_fields=["account", "updated_by", "updated_at"])
    return mapping


def resolve_role_account(*, organization, role: str) -> ChartAccount:
    """The account a role currently points at. Raises MappingMissingError
    if unmapped, so a fee posting fails loudly instead of silently writing
    to a default."""
    mapping = (
        PostingAccountMapping.all_tenants.filter(organization=organization, role=role)
        .select_related("account")
        .first()
    )
    if mapping is None:
        raise MappingMissingError(f"no account is mapped to the {role} posting role")
    return mapping.account
