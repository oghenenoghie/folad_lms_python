import pytest
from apps.accounting.domain.chart_template import (
    CHART_TEMPLATE,
    DEFAULT_ROLE_CODES,
    ROLE_ACCOUNT_TYPES,
    TEMPLATE_BY_CODE,
    TemplateKind,
)
from apps.accounting.domain.numbering import (
    CATEGORY_RANGES,
    CATEGORY_TYPE,
    AccountCategory,
    category_for_number,
    next_free_number,
    validate_number_for_category,
)
from apps.accounting.domain.posting_rules import PostingLine, assert_balanced, mirror_postings
from apps.accounting.domain.school_postings import (
    FeeInvoiceItem,
    build_bad_debt_writeoff_postings,
    build_credit_application_postings,
    build_discount_postings,
    build_fee_invoice_postings,
    build_fee_payment_postings,
    build_gateway_settlement_postings,
)


def _totals(lines):
    return sum(l.debit_minor for l in lines), sum(l.credit_minor for l in lines)


# --- posting rules -----------------------------------------------------------


def test_balanced_entry_passes():
    assert_balanced([PostingLine("a", debit_minor=500), PostingLine("b", credit_minor=500)])


@pytest.mark.parametrize(
    "lines, message",
    [
        ([PostingLine("a", debit_minor=500)], "at least two"),
        ([PostingLine("a", debit_minor=500), PostingLine("b", credit_minor=400)], "does not balance"),
        ([PostingLine("a", debit_minor=500, credit_minor=500), PostingLine("b", credit_minor=0)], "not both or neither"),
        ([PostingLine("a"), PostingLine("b", credit_minor=1)], "not both or neither"),
        ([PostingLine("a", debit_minor=-5), PostingLine("b", credit_minor=-5)], "negative"),
        ([PostingLine("a", debit_minor=5.0), PostingLine("b", credit_minor=5)], "integer"),
        ([PostingLine("a", debit_minor=True), PostingLine("b", credit_minor=1)], "integer"),
    ],
)
def test_bad_entries_are_rejected(lines, message):
    with pytest.raises(ValueError, match=message):
        assert_balanced(lines)


def test_mirror_swaps_sides_and_keeps_dimensions():
    original = [
        PostingLine("a", debit_minor=700, school_id=3, department_id=9),
        PostingLine("b", credit_minor=700, description="x"),
    ]
    mirrored = mirror_postings(original)
    assert mirrored[0] == PostingLine("a", credit_minor=700, school_id=3, department_id=9)
    assert mirrored[1].debit_minor == 700 and mirrored[1].description == "x"
    # posting both nets every account to zero
    net = {}
    for line in [*original, *mirrored]:
        net[line.account] = net.get(line.account, 0) + line.debit_minor - line.credit_minor
    assert net == {"a": 0, "b": 0}


# --- school postings ---------------------------------------------------------


def test_fee_invoice_debits_receivable_and_credits_each_item():
    lines = build_fee_invoice_postings(
        receivable_account="fees_receivable",
        items=[FeeInvoiceItem("tuition_revenue", 8_000_000), FeeInvoiceItem("exam_fees_revenue", 1_500_000)],
    )
    assert _totals(lines) == (9_500_000, 9_500_000)
    assert lines[0].account == "fees_receivable" and lines[0].debit_minor == 9_500_000


def test_fee_invoice_rejects_empty_and_non_positive_items():
    with pytest.raises(ValueError):
        build_fee_invoice_postings(receivable_account="r", items=[])
    with pytest.raises(ValueError):
        build_fee_invoice_postings(receivable_account="r", items=[FeeInvoiceItem("t", 0)])


def test_payment_with_advance_splits_receivable_and_student_credits():
    lines = build_fee_payment_postings(
        cash_account="bank_main",
        receivable_account="fees_receivable",
        student_credits_account="student_credits",
        applied_minor=6_000_000,
        advance_minor=500_000,
    )
    by_account = {l.account: l for l in lines}
    assert by_account["bank_main"].debit_minor == 6_500_000
    assert by_account["fees_receivable"].credit_minor == 6_000_000
    assert by_account["student_credits"].credit_minor == 500_000


def test_payment_without_advance_has_no_student_credit_line():
    lines = build_fee_payment_postings(
        cash_account="c", receivable_account="r", student_credits_account="s", applied_minor=100
    )
    assert [l.account for l in lines] == ["c", "r"]


def test_payment_must_be_positive():
    with pytest.raises(ValueError):
        build_fee_payment_postings(
            cash_account="c", receivable_account="r", student_credits_account="s", applied_minor=0
        )


@pytest.mark.parametrize(
    "builder, kwargs",
    [
        (build_discount_postings, {"discount_account": "d", "receivable_account": "r"}),
        (build_bad_debt_writeoff_postings, {"bad_debt_account": "b", "receivable_account": "r"}),
        (build_credit_application_postings, {"student_credits_account": "s", "receivable_account": "r"}),
    ],
)
def test_two_line_builders_balance_and_reject_non_positive(builder, kwargs):
    lines = builder(amount_minor=250_000, **kwargs)
    assert _totals(lines) == (250_000, 250_000)
    with pytest.raises(ValueError):
        builder(amount_minor=0, **kwargs)
    with pytest.raises(ValueError):
        builder(amount_minor=-1, **kwargs)


def test_gateway_settlement_nets_charges():
    lines = build_gateway_settlement_postings(
        bank_account="bank_main",
        gateway_clearing_account="payment_gateway_clearing",
        charges_account="gateway_charges",
        gross_minor=1_000_000,
        charges_minor=15_000,
    )
    by_account = {l.account: l for l in lines}
    assert by_account["bank_main"].debit_minor == 985_000
    assert by_account["gateway_charges"].debit_minor == 15_000
    assert by_account["payment_gateway_clearing"].credit_minor == 1_000_000


def test_gateway_settlement_with_no_charges_has_two_lines():
    lines = build_gateway_settlement_postings(
        bank_account="b", gateway_clearing_account="g", charges_account="c", gross_minor=100, charges_minor=0
    )
    assert len(lines) == 2


def test_gateway_charges_cannot_swallow_the_settlement():
    with pytest.raises(ValueError):
        build_gateway_settlement_postings(
            bank_account="b", gateway_clearing_account="g", charges_account="c", gross_minor=100, charges_minor=100
        )


# --- numbering ---------------------------------------------------------------


def test_ranges_do_not_overlap_and_cover_known_categories():
    spans = sorted(CATEGORY_RANGES.values())
    for (_, high), (low, _) in zip(spans, spans[1:]):
        assert high < low
    assert set(CATEGORY_RANGES) == set(CATEGORY_TYPE)


@pytest.mark.parametrize(
    "number, expected",
    [("1000", AccountCategory.CURRENT_ASSET), ("4800", AccountCategory.OTHER_INCOME), ("6900", AccountCategory.OPERATING_EXPENSE), ("0999", None), ("12", None), ("abcd", None)],
)
def test_category_for_number(number, expected):
    assert category_for_number(number) == expected


def test_number_must_sit_in_its_category_range():
    validate_number_for_category("1020", AccountCategory.CURRENT_ASSET)
    with pytest.raises(ValueError, match="outside"):
        validate_number_for_category("2000", AccountCategory.CURRENT_ASSET)
    with pytest.raises(ValueError, match="four digits"):
        validate_number_for_category("100", AccountCategory.CURRENT_ASSET)


def test_next_free_number_steps_and_skips_taken():
    assert next_free_number(AccountCategory.CURRENT_ASSET, set()) == "1000"
    assert next_free_number(AccountCategory.CURRENT_ASSET, {"1000", "1010"}) == "1020"


# --- chart template invariants ----------------------------------------------


def test_template_codes_and_numbers_are_unique():
    assert len({a.code for a in CHART_TEMPLATE}) == len(CHART_TEMPLATE)
    assert len({a.number for a in CHART_TEMPLATE}) == len(CHART_TEMPLATE)


def test_every_template_number_is_in_its_category_range_and_type_matches():
    for a in CHART_TEMPLATE:
        validate_number_for_category(a.number, a.category)
        assert CATEGORY_TYPE[a.category] == a.type, a.code


def test_parents_exist_come_first_and_are_headers():
    seen = set()
    for a in CHART_TEMPLATE:
        if a.parent_code:
            assert a.parent_code in seen, f"{a.code} listed before its parent"
            assert TEMPLATE_BY_CODE[a.parent_code].kind == TemplateKind.HEADER
        seen.add(a.code)


def test_default_roles_point_at_correctly_typed_non_optional_accounts():
    for role, code in DEFAULT_ROLE_CODES.items():
        account = TEMPLATE_BY_CODE[code]
        assert account.type in ROLE_ACCOUNT_TYPES[role], role
        assert account.kind == TemplateKind.SYSTEM, role


def test_template_has_no_tax_accounts():
    """Tax treatment of school fees is unverified; the template must not
    pretend otherwise."""
    assert not [a.code for a in CHART_TEMPLATE if "vat" in a.code or "wht" in a.code]


def test_invoice_postings_with_discount_keep_revenue_gross_and_balance():
    from apps.accounting.domain.school_postings import FeeInvoiceItem, build_fee_invoice_postings

    lines = build_fee_invoice_postings(
        receivable_account="fees_receivable",
        items=[FeeInvoiceItem("tuition_revenue", 500_000)],
        discount_account="discounts_scholarships",
        discount_minor=100_000,
    )
    by_account = {line.account: (line.debit_minor, line.credit_minor) for line in lines}
    assert by_account == {
        "fees_receivable": (400_000, 0),
        "discounts_scholarships": (100_000, 0),
        "tuition_revenue": (0, 500_000),
    }


def test_invoice_postings_refuse_bad_discounts():
    import pytest

    from apps.accounting.domain.school_postings import FeeInvoiceItem, build_fee_invoice_postings

    items = [FeeInvoiceItem("tuition_revenue", 500_000)]
    for kwargs in (
        {"discount_minor": 500_000, "discount_account": "d"},   # as large as the invoice
        {"discount_minor": 1},                                   # no account
        {"discount_minor": -1, "discount_account": "d"},         # negative
    ):
        with pytest.raises(ValueError):
            build_fee_invoice_postings(receivable_account="r", items=items, **kwargs)
