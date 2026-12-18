"""Pure double-entry rules: no ORM, no Django.

Ported from Plutus (app/domain/accounting/posting_rules.py). A posting is
a tuple of PostingLine; services.posting_service is the only thing that
persists them. Amounts are integer minor units (kobo), never floats.
"""
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class PostingLine:
    """One side of one account. Exactly one of debit_minor / credit_minor is
    positive; the other is zero (mirrors the database CHECK constraint).

    `account` is the chart account *code* (the immutable slug), not its
    display number. `school_id` and `department_id` are optional reporting
    dimensions (primary keys)."""

    account: str
    debit_minor: int = 0
    credit_minor: int = 0
    description: str = ""
    school_id: int | None = None
    department_id: int | None = None


def assert_balanced(lines: Iterable[PostingLine]) -> None:
    """Raises ValueError unless every line is well-formed and total debits
    equal total credits. The database repeats the balance check in a
    deferred trigger; this runs first so a bad posting fails with a readable
    message before anything is written."""
    materialised = list(lines)
    if len(materialised) < 2:
        raise ValueError("a journal entry needs at least two lines")
    total_debit = 0
    total_credit = 0
    for line in materialised:
        for value in (line.debit_minor, line.credit_minor):
            if not isinstance(value, int) or isinstance(value, bool):
                raise ValueError("amounts must be integer minor units")
        if line.debit_minor < 0 or line.credit_minor < 0:
            raise ValueError("amounts cannot be negative")
        if (line.debit_minor > 0) == (line.credit_minor > 0):
            raise ValueError(
                f"line for {line.account} must be either a debit or a credit, not both or neither"
            )
        total_debit += line.debit_minor
        total_credit += line.credit_minor
    if total_debit != total_credit:
        raise ValueError(
            f"entry does not balance: debits {total_debit} != credits {total_credit}"
        )


def mirror_postings(
    lines: Iterable[PostingLine], *, description: str | None = None
) -> tuple[PostingLine, ...]:
    """The correcting entry for `lines`: every line with debit and credit
    swapped, same account, same amount, same dimensions. Applied after the
    original it nets every account back to where it started."""
    return tuple(
        PostingLine(
            account=line.account,
            debit_minor=line.credit_minor,
            credit_minor=line.debit_minor,
            description=description if description is not None else line.description,
            school_id=line.school_id,
            department_id=line.department_id,
        )
        for line in lines
    )
