from apps.tenancy.context import TenantContextError, get_current_organization_id


def require_tenant_context(organization) -> None:
    """Accounting writes must run with the tenant context (and therefore the
    Postgres RLS GUC) activated for the same organization they act on.
    Without this a caller could pass organization A explicitly while the
    session is scoped to B, and the explicit argument and the database would
    disagree about whose books are being written."""
    current = get_current_organization_id()
    if current is None or current != organization.id:
        raise TenantContextError(
            "accounting services require activate_organization() for the organization being acted on"
        )
