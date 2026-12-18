"""Posting builders for school fee events.

Each builder turns one business event into balanced PostingLines using
account *codes* the caller has already resolved (via the role mappings in
services.mapping_service). Nothing here touches the database. The fee
module (milestone 8) calls these; the accounting app does not depend on it.

Conventions:
- A fee invoice recognises revenue when billed (accrual): Dr fees
  receivable, Cr revenue per fee item.
- Money received before it is billed (an overpayment or advance) is a
  liability, not income: Cr student credits.
- Discounts and scholarships reduce what the student owes: Dr discount
  account, Cr fees receivable.
- Refunds are not built here. A refund reverses the payment journal
  (posting_service.reverse_journal), per ARCHITECTURE.md section 18.
"""
from collections.abc import Sequence
from dataclasses import dataclass

from .posting_rules import PostingLine, assert_balanced


@dataclass(frozen=True)
class FeeInvoiceItem:
    revenue_account: str
    amount_minor: int
    description: str = ""


def _require_positive(amount_minor: int, label: str) -> None:
    if not isinstance(amount_minor, int) or isinstance(amount_minor, bool) or amount_minor <= 0:
        raise ValueError(f"{label} must be a positive integer amount in minor units")


def build_fee_invoice_postings(
    *,
    receivable_account: str,
    items: Sequence[FeeInvoiceItem],
    school_id: int | None = None,
    description: str = "",
    discount_account: str | None = None,
    discount_minor: int = 0,
) -> tuple[PostingLine, ...]:
    """Dr fees receivable (what the student owes) / Cr revenue (one line per
    fee item, at the gross price).

    When the invoice carries discounts or scholarships, pass the total as
    `discount_minor` and the account as `discount_account`: revenue stays
    gross and the discount is its own debit (a contra-revenue account), so
    reports show what was given away. Receivable is the net."""
    if not items:
        raise ValueError("a fee invoice needs at least one item")
    for item in items:
        _require_positive(item.amount_minor, "a fee item amount")
    total = sum(item.amount_minor for item in items)
    if discount_minor < 0 or isinstance(discount_minor, bool):
        raise ValueError("a discount amount cannot be negative")
    if discount_minor and not discount_account:
        raise ValueError("a discount needs a discount account")
    if discount_minor >= total:
        raise ValueError("a discount cannot be as large as the invoice")
    lines = [
        PostingLine(receivable_account, debit_minor=total - discount_minor, description=description, school_id=school_id),
        *(
            [PostingLine(discount_account, debit_minor=discount_minor, description=description, school_id=school_id)]
            if discount_minor
            else []
        ),
        *(
            PostingLine(
                item.revenue_account,
                credit_minor=item.amount_minor,
                description=item.description or description,
                school_id=school_id,
            )
            for item in items
        ),
    ]
    assert_balanced(lines)
    return tuple(lines)


def build_fee_payment_postings(
    *,
    cash_account: str,
    receivable_account: str,
    student_credits_account: str,
    applied_minor: int,
    advance_minor: int = 0,
    school_id: int | None = None,
    description: str = "",
) -> tuple[PostingLine, ...]:
    """Money received: Dr cash/bank (everything received) / Cr fees
    receivable (the part settling invoices) and, for any excess, Cr student
    credits (held as a liability until applied to a future invoice)."""
    if applied_minor < 0 or advance_minor < 0:
        raise ValueError("payment amounts cannot be negative")
    if applied_minor + advance_minor <= 0:
        raise ValueError("a payment must be for a positive amount")
    lines = [
        PostingLine(
            cash_account,
            debit_minor=applied_minor + advance_minor,
            description=description,
            school_id=school_id,
        )
    ]
    if applied_minor:
        lines.append(
            PostingLine(receivable_account, credit_minor=applied_minor, description=description, school_id=school_id)
        )
    if advance_minor:
        lines.append(
            PostingLine(
                student_credits_account,
                credit_minor=advance_minor,
                description=description,
                school_id=school_id,
            )
        )
    assert_balanced(lines)
    return tuple(lines)


def build_fee_refund_postings(
    *,
    cash_account: str,
    receivable_account: str,
    amount_minor: int,
    school_id: int | None = None,
    description: str = "",
) -> tuple[PostingLine, ...]:
    """Money returned against a payment: Dr fees receivable (the invoice is
    owed again) / Cr cash or bank. Partial refunds are normal, so this is its
    own posting rather than a reversal of the whole payment journal."""
    _require_positive(amount_minor, "a refund amount")
    lines = (
        PostingLine(receivable_account, debit_minor=amount_minor, description=description, school_id=school_id),
        PostingLine(cash_account, credit_minor=amount_minor, description=description, school_id=school_id),
    )
    assert_balanced(lines)
    return lines


def build_discount_postings(
    *,
    discount_account: str,
    receivable_account: str,
    amount_minor: int,
    school_id: int | None = None,
    description: str = "",
) -> tuple[PostingLine, ...]:
    """A discount or scholarship applied to an invoice: Dr discounts and
    scholarships / Cr fees receivable."""
    _require_positive(amount_minor, "a discount amount")
    lines = (
        PostingLine(discount_account, debit_minor=amount_minor, description=description, school_id=school_id),
        PostingLine(receivable_account, credit_minor=amount_minor, description=description, school_id=school_id),
    )
    assert_balanced(lines)
    return lines


def build_bad_debt_writeoff_postings(
    *,
    bad_debt_account: str,
    receivable_account: str,
    amount_minor: int,
    school_id: int | None = None,
    description: str = "",
) -> tuple[PostingLine, ...]:
    """Writing off fees that will not be collected: Dr bad debt expense /
    Cr fees receivable."""
    _require_positive(amount_minor, "a write-off amount")
    lines = (
        PostingLine(bad_debt_account, debit_minor=amount_minor, description=description, school_id=school_id),
        PostingLine(receivable_account, credit_minor=amount_minor, description=description, school_id=school_id),
    )
    assert_balanced(lines)
    return lines


def build_credit_application_postings(
    *,
    student_credits_account: str,
    receivable_account: str,
    amount_minor: int,
    school_id: int | None = None,
    description: str = "",
) -> tuple[PostingLine, ...]:
    """Applying a student's advance to an invoice: Dr student credits /
    Cr fees receivable."""
    _require_positive(amount_minor, "a credit application amount")
    lines = (
        PostingLine(student_credits_account, debit_minor=amount_minor, description=description, school_id=school_id),
        PostingLine(receivable_account, credit_minor=amount_minor, description=description, school_id=school_id),
    )
    assert_balanced(lines)
    return lines


def build_gateway_settlement_postings(
    *,
    bank_account: str,
    gateway_clearing_account: str,
    charges_account: str,
    gross_minor: int,
    charges_minor: int,
    description: str = "",
) -> tuple[PostingLine, ...]:
    """A payment gateway (Paystack, Flutterwave) settling to the bank: the
    gross collected leaves the clearing account, the gateway keeps its
    charges, and the net lands in the bank. Dr bank (net) / Dr gateway
    charges / Cr gateway clearing (gross)."""
    _require_positive(gross_minor, "a settlement gross amount")
    if charges_minor < 0 or charges_minor >= gross_minor:
        raise ValueError("gateway charges must be zero or more and less than the gross amount")
    net = gross_minor - charges_minor
    lines = [PostingLine(bank_account, debit_minor=net, description=description)]
    if charges_minor:
        lines.append(PostingLine(charges_account, debit_minor=charges_minor, description=description))
    lines.append(PostingLine(gateway_clearing_account, credit_minor=gross_minor, description=description))
    assert_balanced(lines)
    return tuple(lines)
