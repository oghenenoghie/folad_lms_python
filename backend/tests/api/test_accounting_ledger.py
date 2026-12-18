import uuid
from datetime import date

import pytest
from apps.accounting.domain.posting_rules import PostingLine
from apps.accounting.models import (
    AccountingPeriod,
    ChartAccount,
    JournalEntry,
    LedgerEntry,
    PostingAccountMapping,
)
from apps.accounting.services import (
    chart_service,
    mapping_service,
    period_service,
    posting_service,
    report_service,
)
from apps.accounting.services.errors import (
    AccountingError,
    DuplicatePostingError,
    MappingMissingError,
    PeriodLockedError,
)
from apps.tenancy.context import TenantContextError, activate_organization
from django.db import DatabaseError, connection, transaction

postgres_only = pytest.mark.skipif(connection.vendor != "postgresql", reason="Postgres-only guarantee")
D = date(2026, 1, 15)


@pytest.fixture
def books(organization):
    """An organization with the default school chart seeded."""
    activate_organization(organization.id)
    chart_service.seed_default_chart(organization=organization)
    return organization


def _post(org, lines, **kw):
    kw.setdefault("entry_date", D)
    kw.setdefault("source_type", "manual")
    kw.setdefault("source_event", "manual.posted")
    kw.setdefault("description", "test entry")
    return posting_service.post_journal(organization=org, lines=lines, **kw)


def _invoice_lines(amount=1_000_000):
    return [
        PostingLine("fees_receivable", debit_minor=amount),
        PostingLine("tuition_revenue", credit_minor=amount),
    ]


# --- chart + mappings --------------------------------------------------------


def test_seed_creates_system_accounts_headers_and_default_mappings(books):
    accounts = {a.code: a for a in ChartAccount.all_tenants.filter(organization=books)}
    assert accounts["bank_main"].parent.code == "hdr_cash_bank"
    assert accounts["bank_main"].level == 2
    assert accounts["hdr_cash_bank"].is_posting is False
    assert "salaries_expense" not in accounts  # optional, not seeded by default
    mapped = {m.role for m in PostingAccountMapping.all_tenants.filter(organization=books)}
    assert "FEES_RECEIVABLE" in mapped and "BANK_DEFAULT" in mapped


def test_seed_is_idempotent_and_optional_adds_more(books):
    assert chart_service.seed_default_chart(organization=books) == []
    extra = chart_service.seed_default_chart(organization=books, include_optional=True)
    codes = {a.code for a in extra}
    assert "salaries_expense" in codes and "tuition_revenue" not in codes


def test_seed_never_overwrites_a_renamed_account(books):
    account = ChartAccount.all_tenants.get(organization=books, code="tuition_revenue")
    chart_service.update_account(account=account, name="School Fees")
    chart_service.seed_default_chart(organization=books)
    account.refresh_from_db()
    assert account.name == "School Fees"


def test_seed_takes_a_free_number_when_template_number_is_taken(organization):
    activate_organization(organization.id)
    chart_service.create_account(organization=organization, name="Legacy", category="current_asset", account_number="1020")
    chart_service.seed_default_chart(organization=organization)
    bank = ChartAccount.all_tenants.get(organization=organization, code="bank_main")
    assert bank.account_number != "1020"
    assert bank.account_number.startswith("1")


def test_create_account_assigns_code_number_and_type(books):
    account = chart_service.create_account(organization=books, name="Science Lab Fees", category="revenue")
    assert account.code == "custom_science_lab_fees"
    assert account.type == "revenue" and account.is_system is False
    assert 4000 <= int(account.account_number) <= 4799
    again = chart_service.create_account(organization=books, name="Science Lab Fees", category="revenue")
    assert again.code == "custom_science_lab_fees_2"


def test_create_account_rejects_bad_number_and_duplicate(books):
    with pytest.raises(AccountingError, match="outside"):
        chart_service.create_account(organization=books, name="X", category="revenue", account_number="1100")
    with pytest.raises(AccountingError, match="already in use"):
        chart_service.create_account(organization=books, name="X", category="current_asset", account_number="1020")


def test_child_account_requires_a_matching_header_parent(books):
    header = ChartAccount.all_tenants.get(organization=books, code="hdr_cash_bank")
    child = chart_service.create_account(
        organization=books, name="Domiciliary Account", category="current_asset", parent=header
    )
    assert child.level == 2 and child.parent_id == header.id
    posting = ChartAccount.all_tenants.get(organization=books, code="bank_main")
    with pytest.raises(AccountingError, match="header"):
        chart_service.create_account(organization=books, name="Y", category="current_asset", parent=posting)
    with pytest.raises(AccountingError, match="same type"):
        chart_service.create_account(organization=books, name="Z", category="revenue", parent=header)


def test_cannot_deactivate_mapped_or_funded_account(books):
    bank = ChartAccount.all_tenants.get(organization=books, code="bank_main")
    with pytest.raises(AccountingError, match="posting role"):
        chart_service.update_account(account=bank, is_active=False)
    custom = chart_service.create_account(organization=books, name="Petty Cash", category="current_asset")
    _post(books, [PostingLine(custom.code, debit_minor=500), PostingLine("owners_equity", credit_minor=500)])
    with pytest.raises(AccountingError, match="balance"):
        chart_service.update_account(account=custom, is_active=False)


def test_mapping_type_guard_and_resolution(books):
    revenue = ChartAccount.all_tenants.get(organization=books, code="tuition_revenue")
    with pytest.raises(AccountingError, match="must map to"):
        mapping_service.update_mapping(organization=books, role="FEES_RECEIVABLE", account=revenue)
    with pytest.raises(AccountingError, match="unknown posting role"):
        mapping_service.update_mapping(organization=books, role="NOPE", account=revenue)
    other = chart_service.create_account(organization=books, name="Fees Due 2", category="current_asset")
    mapping_service.update_mapping(organization=books, role="FEES_RECEIVABLE", account=other)
    assert mapping_service.resolve_role_account(organization=books, role="FEES_RECEIVABLE").pk == other.pk


def test_unmapped_role_fails_loudly(organization):
    activate_organization(organization.id)
    with pytest.raises(MappingMissingError):
        mapping_service.resolve_role_account(organization=organization, role="FEES_RECEIVABLE")


def test_mapping_cannot_point_at_another_organizations_account(books, other_organization):
    activate_organization(other_organization.id)
    chart_service.seed_default_chart(organization=other_organization)
    foreign = ChartAccount.all_tenants.get(organization=other_organization, code="fees_receivable")
    activate_organization(books.id)
    with pytest.raises(AccountingError, match="not found"):
        mapping_service.update_mapping(organization=books, role="FEES_RECEIVABLE", account=foreign)


# --- posting -----------------------------------------------------------------


def test_posting_writes_header_and_lines_in_minor_units(books, user_factory):
    actor = user_factory(organization=books)
    journal = _post(books, _invoice_lines(1_250_050), reference="INV-1", actor=actor)
    assert journal.currency_code == "NGN" and journal.created_by_id == actor.id
    lines = list(journal.lines.order_by("id"))
    assert [(line.account.code, line.debit_minor, line.credit_minor) for line in lines] == [
        ("fees_receivable", 1_250_050, 0),
        ("tuition_revenue", 0, 1_250_050),
    ]


def test_unbalanced_entry_writes_nothing(books):
    with pytest.raises(AccountingError, match="does not balance"):
        _post(books, [PostingLine("fees_receivable", debit_minor=100), PostingLine("tuition_revenue", credit_minor=90)])
    assert JournalEntry.all_tenants.count() == 0 and LedgerEntry.all_tenants.count() == 0


def test_unknown_inactive_and_header_accounts_are_rejected(books):
    with pytest.raises(AccountingError, match="unknown account code"):
        _post(books, [PostingLine("nope", debit_minor=1), PostingLine("tuition_revenue", credit_minor=1)])
    with pytest.raises(AccountingError, match="header"):
        _post(books, [PostingLine("hdr_cash_bank", debit_minor=1), PostingLine("tuition_revenue", credit_minor=1)])
    spare = chart_service.create_account(organization=books, name="Spare", category="current_asset")
    chart_service.update_account(account=spare, is_active=False)
    with pytest.raises(AccountingError, match="inactive"):
        _post(books, [PostingLine(spare.code, debit_minor=1), PostingLine("tuition_revenue", credit_minor=1)])


def test_unknown_source_type_and_blank_description_rejected(books):
    with pytest.raises(AccountingError, match="source type"):
        _post(books, _invoice_lines(), source_type="made_up")
    with pytest.raises(AccountingError, match="description"):
        _post(books, _invoice_lines(), description="  ")


def test_same_business_event_cannot_be_posted_twice(books):
    source = uuid.uuid4()
    first = _post(books, _invoice_lines(), source_type="fee_invoice", source_id=source, source_event="invoice.issued")
    with pytest.raises(DuplicatePostingError) as caught:
        _post(books, _invoice_lines(), source_type="fee_invoice", source_id=source, source_event="invoice.issued")
    assert caught.value.journal.pk == first.pk
    # a different event on the same document is allowed
    _post(books, _invoice_lines(), source_type="fee_invoice", source_id=source, source_event="invoice.cancelled")
    assert JournalEntry.all_tenants.count() == 2


def test_manual_entries_without_source_id_are_not_deduplicated(books):
    _post(books, _invoice_lines())
    _post(books, _invoice_lines())
    assert JournalEntry.all_tenants.count() == 2


def test_posting_requires_matching_tenant_context(books, other_organization):
    activate_organization(other_organization.id)
    with pytest.raises(TenantContextError):
        _post(books, _invoice_lines())
    activate_organization(None)
    with pytest.raises(TenantContextError):
        _post(books, _invoice_lines())


def test_fee_cycle_end_to_end_balances(books):
    """Invoice, part payment with an advance, a discount and a gateway
    settlement: the trial balance must balance and the receivable be right."""
    from apps.accounting.domain.school_postings import (
        FeeInvoiceItem,
        build_discount_postings,
        build_fee_invoice_postings,
        build_fee_payment_postings,
        build_gateway_settlement_postings,
    )

    _post(books, build_fee_invoice_postings(
        receivable_account="fees_receivable",
        items=[FeeInvoiceItem("tuition_revenue", 9_000_000), FeeInvoiceItem("other_income", 1_000_000)],
    ))
    _post(books, build_discount_postings(
        discount_account="discounts_scholarships", receivable_account="fees_receivable", amount_minor=500_000
    ))
    _post(books, build_fee_payment_postings(
        cash_account="payment_gateway_clearing", receivable_account="fees_receivable",
        student_credits_account="student_credits", applied_minor=4_000_000, advance_minor=250_000,
    ))
    _post(books, build_gateway_settlement_postings(
        bank_account="bank_main", gateway_clearing_account="payment_gateway_clearing",
        charges_account="gateway_charges", gross_minor=4_250_000, charges_minor=63_750,
    ))
    tb = report_service.trial_balance(organization=books)
    assert tb.is_balanced
    by_code = {r.code: r.balance_minor for r in tb.rows}
    assert by_code["fees_receivable"] == 10_000_000 - 500_000 - 4_000_000
    assert by_code["student_credits"] == -250_000
    assert by_code["payment_gateway_clearing"] == 0
    assert by_code["bank_main"] == 4_250_000 - 63_750
    assert by_code["gateway_charges"] == 63_750


# --- dimensions --------------------------------------------------------------


def test_department_implies_school_and_mismatch_is_rejected(books, school_factory, department_factory):
    school = school_factory(organization=books, code="A")
    other_school = school_factory(organization=books, name="Second", code="B")
    dept = department_factory(school=school)
    journal = _post(books, [
        PostingLine("fees_receivable", debit_minor=10, department_id=dept.id),
        PostingLine("tuition_revenue", credit_minor=10),
    ])
    assert journal.lines.get(account__code="fees_receivable").school_id == school.id
    with pytest.raises(AccountingError, match="does not belong"):
        _post(books, [
            PostingLine("fees_receivable", debit_minor=10, school_id=other_school.id, department_id=dept.id),
            PostingLine("tuition_revenue", credit_minor=10),
        ])


def test_another_organizations_school_is_rejected(books, other_organization, school_factory):
    foreign = school_factory(organization=other_organization, code="Z")
    activate_organization(books.id)
    with pytest.raises(AccountingError, match="school not found"):
        _post(books, [
            PostingLine("fees_receivable", debit_minor=10, school_id=foreign.id),
            PostingLine("tuition_revenue", credit_minor=10),
        ])


def test_trial_balance_can_be_filtered_by_school(books, school_factory):
    a = school_factory(organization=books, code="A")
    b = school_factory(organization=books, name="Second", code="B")
    for school, amount in ((a, 100), (b, 700)):
        _post(books, [
            PostingLine("fees_receivable", debit_minor=amount, school_id=school.id),
            PostingLine("tuition_revenue", credit_minor=amount, school_id=school.id),
        ])
    tb = report_service.trial_balance(organization=books, school_id=b.id)
    assert tb.total_debit_minor == 700 and tb.is_balanced


# --- periods -----------------------------------------------------------------


def test_generate_periods_twelve_months_and_fiscal_year_straddle(books, user_factory):
    periods = period_service.generate_periods(organization=books, fiscal_year=2025, start_month=9)
    assert len(periods) == 12
    assert periods[0].name == "2025-09" and periods[-1].name == "2026-08"
    assert periods[3].start_date == date(2025, 12, 1) and periods[4].start_date == date(2026, 1, 1)
    with pytest.raises(AccountingError, match="already has"):
        period_service.generate_periods(organization=books, fiscal_year=2025, start_month=9)
    with pytest.raises(AccountingError, match="overlap"):
        period_service.generate_periods(organization=books, fiscal_year=2026, start_month=1)
    with pytest.raises(AccountingError, match="start_month"):
        period_service.generate_periods(organization=books, fiscal_year=2030, start_month=13)


def test_closed_period_blocks_posting_until_reopened(books, user_factory):
    actor = user_factory(organization=books)
    period_service.generate_periods(organization=books, fiscal_year=2026)
    january = AccountingPeriod.all_tenants.get(organization=books, name="2026-01")
    _post(books, _invoice_lines())  # open: fine
    period_service.close_period(period=january, actor=actor)
    with pytest.raises(PeriodLockedError, match="closed accounting period"):
        _post(books, _invoice_lines())
    with pytest.raises(AccountingError, match="already closed"):
        period_service.close_period(period=january, actor=actor)
    with pytest.raises(AccountingError, match="at least 5"):
        period_service.reopen_period(period=january, actor=actor, reason="no")
    reopened = period_service.reopen_period(period=january, actor=actor, reason="late bank advice")
    assert reopened.reopen_reason == "late bank advice" and reopened.reopened_by_id == actor.id
    _post(books, _invoice_lines())
    with pytest.raises(AccountingError, match="only a closed"):
        period_service.reopen_period(period=january, actor=actor, reason="again please")


def test_once_periods_exist_a_date_outside_all_of_them_is_refused(books):
    _post(books, _invoice_lines(), entry_date=date(2031, 6, 1))  # no periods yet: unrestricted
    period_service.generate_periods(organization=books, fiscal_year=2026)
    with pytest.raises(PeriodLockedError, match="outside every defined"):
        _post(books, _invoice_lines(), entry_date=date(2031, 6, 1))


# --- reversal ----------------------------------------------------------------


def test_reversal_nets_every_account_to_zero_and_links_back(books, user_factory):
    actor = user_factory(organization=books)
    original = _post(books, _invoice_lines(777))
    reversal = posting_service.reverse_journal(
        organization=books, journal=original, reversal_date=D, reason="billed in error", actor=actor
    )
    assert reversal.reversal_of_id == original.id and reversal.source_type == "reversal"
    tb = report_service.trial_balance(organization=books)
    assert all(r.balance_minor == 0 for r in tb.rows) and tb.total_debit_minor == 1554
    assert original.reversed_by.pk == reversal.pk


def test_reversal_rules(books):
    original = _post(books, _invoice_lines())
    with pytest.raises(AccountingError, match="reason is required"):
        posting_service.reverse_journal(organization=books, journal=original, reversal_date=D, reason=" ")
    reversal = posting_service.reverse_journal(organization=books, journal=original, reversal_date=D, reason="oops")
    with pytest.raises(AccountingError, match="already been reversed"):
        posting_service.reverse_journal(organization=books, journal=original, reversal_date=D, reason="again")
    with pytest.raises(AccountingError, match="cannot itself be reversed"):
        posting_service.reverse_journal(organization=books, journal=reversal, reversal_date=D, reason="undo")


def test_reversal_respects_closed_periods_and_deactivated_accounts(books, user_factory):
    actor = user_factory(organization=books)
    spare = chart_service.create_account(organization=books, name="Temp Fund", category="current_asset")
    original = _post(books, [PostingLine(spare.code, debit_minor=50), PostingLine("owners_equity", credit_minor=50)])
    # a reversal that would net the balance back to zero lets the account be deactivated...
    posting_service.reverse_journal(organization=books, journal=original, reversal_date=D, reason="correction")
    chart_service.update_account(account=spare, is_active=False)  # balance is zero now
    # ...and a closed period still blocks a reversal dated in it
    period_service.generate_periods(organization=books, fiscal_year=2026)
    other = _post(books, _invoice_lines())
    period_service.close_period(period=AccountingPeriod.all_tenants.get(organization=books, name="2026-01"), actor=actor)
    with pytest.raises(PeriodLockedError):
        posting_service.reverse_journal(organization=books, journal=other, reversal_date=D, reason="late fix")


def test_reversal_copies_dimensions(books, school_factory):
    school = school_factory(organization=books, code="A")
    original = _post(books, [
        PostingLine("fees_receivable", debit_minor=5, school_id=school.id),
        PostingLine("tuition_revenue", credit_minor=5, school_id=school.id),
    ])
    reversal = posting_service.reverse_journal(organization=books, journal=original, reversal_date=D, reason="fix")
    assert set(reversal.lines.values_list("school_id", flat=True)) == {school.id}


# --- reports -----------------------------------------------------------------


def test_trial_balance_respects_as_of_and_orders_by_type(books):
    _post(books, _invoice_lines(100), entry_date=date(2026, 1, 10))
    _post(books, _invoice_lines(900), entry_date=date(2026, 3, 10))
    early = report_service.trial_balance(organization=books, as_of=date(2026, 2, 1))
    assert early.total_debit_minor == 100
    assert [r.type for r in early.rows] == ["asset", "revenue"]
    assert report_service.trial_balance(organization=books).total_debit_minor == 1000


def test_account_ledger_running_balance_and_opening(books):
    _post(books, _invoice_lines(100), entry_date=date(2026, 1, 10))
    _post(books, _invoice_lines(40), entry_date=date(2026, 2, 10))
    receivable = ChartAccount.all_tenants.get(organization=books, code="fees_receivable")
    full = report_service.account_ledger(account=receivable)
    assert [e["balance_minor"] for e in full["entries"]] == [100, 140]
    later = report_service.account_ledger(account=receivable, date_from=date(2026, 2, 1))
    assert later["opening_balance_minor"] == 100 and later["closing_balance_minor"] == 140
    assert len(later["entries"]) == 1


# --- database guarantees (Postgres only) --------------------------------------


@postgres_only
def test_ledger_and_journal_rows_cannot_be_updated_or_deleted(books):
    journal = _post(books, _invoice_lines())
    line = journal.lines.first()
    for sql, params in [
        ("UPDATE accounting_ledger_entry SET debit_minor = debit_minor + 1 WHERE id = %s", [line.id]),
        ("DELETE FROM accounting_ledger_entry WHERE id = %s", [line.id]),
        ("UPDATE accounting_journal_entry SET description = 'x' WHERE id = %s", [journal.id]),
        ("DELETE FROM accounting_journal_entry WHERE id = %s", [journal.id]),
    ]:
        with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(sql, params)


@postgres_only
def test_database_rejects_an_unbalanced_journal_even_if_python_is_bypassed(books):
    journal = JournalEntry.all_tenants.create(
        organization=books, entry_date=D, source_type="manual", source_event="x", description="raw"
    )
    account = ChartAccount.all_tenants.get(organization=books, code="fees_receivable")
    with pytest.raises(DatabaseError, match="unbalanced"), transaction.atomic():
        LedgerEntry.all_tenants.create(organization=books, journal=journal, account=account, debit_minor=100)
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


@postgres_only
def test_database_rejects_a_line_pointing_at_another_tenants_account(books, other_organization):
    activate_organization(other_organization.id)
    chart_service.seed_default_chart(organization=other_organization)
    foreign = ChartAccount.all_tenants.get(organization=other_organization, code="fees_receivable")
    activate_organization(books.id)
    journal = JournalEntry.all_tenants.create(
        organization=books, entry_date=D, source_type="manual", source_event="x", description="raw"
    )
    with pytest.raises(DatabaseError, match="does not match"), transaction.atomic():
        LedgerEntry.all_tenants.create(organization=books, journal=journal, account=foreign, debit_minor=1)


@postgres_only
def test_single_sided_and_non_negative_check_constraints(books):
    journal = JournalEntry.all_tenants.create(
        organization=books, entry_date=D, source_type="manual", source_event="x", description="raw"
    )
    account = ChartAccount.all_tenants.get(organization=books, code="fees_receivable")
    for debit, credit in [(5, 5), (0, 0), (-5, 0)]:
        with pytest.raises(DatabaseError), transaction.atomic():
            LedgerEntry.all_tenants.create(
                organization=books, journal=journal, account=account, debit_minor=debit, credit_minor=credit
            )


@postgres_only
def test_rls_hides_other_tenants_ledger_even_for_raw_sql(books, other_organization):
    _post(books, _invoice_lines())
    activate_organization(other_organization.id)
    with connection.cursor() as cursor:
        for table in ("accounting_ledger_entry", "accounting_journal_entry", "accounting_chart_account"):
            cursor.execute(f"SELECT COUNT(*) FROM {table}")
            assert cursor.fetchone()[0] == 0, table
    activate_organization(books.id)
    with connection.cursor() as cursor:
        cursor.execute("SELECT COUNT(*) FROM accounting_ledger_entry")
        assert cursor.fetchone()[0] == 2


def test_tenant_manager_fails_closed_without_context(books):
    _post(books, _invoice_lines())
    activate_organization(None)
    assert list(JournalEntry.objects.all()) == [] and list(LedgerEntry.objects.all()) == []
