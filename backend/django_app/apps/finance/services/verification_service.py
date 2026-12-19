"""Signed invoice verification tokens (the QR code on an invoice).

The token is `<invoice public_id>.<signature>`. The signature is an HMAC over
the facts that make an invoice what it is: its id, number, total, currency and
issue time. A scan re-computes the signature from the invoice as it is now, so
an invoice whose number or amount was changed after the QR was printed (or a
forged invoice carrying someone else's QR) fails verification. Status and
payments are deliberately not signed: they legitimately change, and are shown
live. Stateless: no migration, nothing stored.
"""

import base64
import hashlib
import hmac
import uuid

from django.conf import settings

from apps.tenancy.context import activate_platform_mode, deactivate_platform_mode

from ..models import Invoice


def _signature(invoice: Invoice) -> str:
    issued = invoice.issued_at.isoformat() if invoice.issued_at else ""
    message = f"{invoice.public_id}|{invoice.invoice_number}|{invoice.total_minor}|{invoice.currency_code}|{issued}"
    digest = hmac.new(settings.INVOICE_VERIFY_KEY.encode(), message.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest[:16]).decode().rstrip("=")


def token_for(invoice: Invoice) -> str | None:
    if invoice.status == "draft" or invoice.issued_at is None:
        return None
    return f"{invoice.public_id}.{_signature(invoice)}"


def verify(token: str) -> tuple[str, Invoice | None]:
    """Returns (result, invoice). result is 'authentic', 'altered' or 'unknown'.

    The single deliberately public, cross-tenant lookup for invoices: platform
    mode is enabled only for this one query on an exact public_id, then cleared.
    """
    try:
        raw_id, _, sig = token.partition(".")
        public_id = uuid.UUID(raw_id)
    except (ValueError, AttributeError):
        return "unknown", None
    activate_platform_mode()
    try:
        invoice = (
            Invoice.all_tenants.filter(public_id=public_id, deleted_at__isnull=True)
            .exclude(status="draft")
            .select_related("school", "student")
            .first()
        )
    finally:
        deactivate_platform_mode()
    if invoice is None or invoice.issued_at is None:
        return "unknown", None
    if not hmac.compare_digest(sig, _signature(invoice)):
        return "altered", None
    return "authentic", invoice
