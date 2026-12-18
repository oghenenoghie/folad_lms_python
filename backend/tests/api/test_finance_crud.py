import pytest
from django.db import ProgrammingError, connection, transaction

from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.finance.models import Invoice, LedgerEntry
from apps.tenancy.context import activate_organization


def _grant(user, *codes):
    role = Role.objects.create(name=f"ROLE_{user.pk}_{'_'.join(codes)}"[:100], label="Test Role")
    for code in codes:
        RolePermission.objects.create(role=role, permission=Permission.objects.get(code=code))
    UserRole.objects.create(user=user, role=role)


def _login(api_client, email, password):
    resp = api_client.post("/api/v1/auth/login", {"email": email, "password": password}, format="json")
    token = resp.json()["data"]["access"]
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")


@pytest.fixture
def finance_fixture_set(organization, school_factory, academic_year_factory, term_factory, student_factory):
    school = school_factory(organization=organization)
    academic_year = academic_year_factory(school=school)
    term = term_factory(academic_year=academic_year)
    student = student_factory(school=school)
    return {"school": school, "academic_year": academic_year, "term": term, "student": student}


def _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory):
    term = finance_fixture_set["term"]
    student = finance_fixture_set["student"]
    fee_structure = fee_structure_factory(term=term)
    fee_item_factory(fee_structure=fee_structure, name="Tuition", amount_minor=500_000)

    create = api_client.post(
        "/api/v1/invoices",
        {
            "student": str(student.public_id),
            "term": str(term.public_id),
            "invoice_number": "INV-1001",
        },
        format="json",
    )
    assert create.status_code == 201
    invoice_public_id = create.json()["data"]["public_id"]

    fee_item_public_id = fee_structure.items.get(name="Tuition").public_id
    add_line = api_client.post(
        "/api/v1/invoice-lines",
        {"invoice": invoice_public_id, "fee_item": str(fee_item_public_id)},
        format="json",
    )
    assert add_line.status_code == 201

    issue = api_client.post(f"/api/v1/invoices/{invoice_public_id}/issue")
    assert issue.status_code == 200, issue.json()
    assert issue.json()["data"]["status"] == "issued"
    assert issue.json()["data"]["total_minor"] == 500_000
    return invoice_public_id


def _trial_balance(api_client):
    return api_client.get("/api/v1/accounting/reports/trial-balance").json()["data"]


@pytest.mark.django_db
def test_invoice_lifecycle_issue_posts_balanced_ledger_entries(
    api_client, organization, user_factory, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    user = user_factory(organization=organization, email="a@example.com", password="s3cret-pass!")
    _grant(
        user, "invoices.view", "invoices.create", "invoices.issue",
        "invoice_lines.view", "invoice_lines.create", "accounting_reports.view",
    )
    _login(api_client, "a@example.com", "s3cret-pass!")

    _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory)

    tb = _trial_balance(api_client)
    assert tb["is_balanced"] is True
    balances = {r["code"]: r["balance_minor"] for r in tb["rows"]}
    assert balances == {"fees_receivable": 500_000, "tuition_revenue": -500_000}
    assert LedgerEntry.all_tenants.count() == 0  # the legacy finance ledger is no longer written


@pytest.mark.django_db
def test_invoice_lines_locked_once_issued(
    api_client, organization, user_factory, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    user = user_factory(organization=organization, email="a@example.com", password="s3cret-pass!")
    _grant(
        user, "invoices.view", "invoices.create", "invoices.issue",
        "invoice_lines.view", "invoice_lines.create", "invoice_lines.update",
    )
    _login(api_client, "a@example.com", "s3cret-pass!")

    invoice_public_id = _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory)

    blocked = api_client.post(
        "/api/v1/invoice-lines",
        {"invoice": invoice_public_id, "description": "Extra charge", "unit_amount_minor": 1000},
        format="json",
    )
    assert blocked.status_code == 409


# transaction=True: payment_service enqueues the receipt task via
# transaction.on_commit(), which never fires under the default rollback-only
# django_db fixture — this test needs a real commit to observe it.
@pytest.mark.django_db(transaction=True)
def test_record_payment_partial_then_full_updates_invoice_status(
    api_client, organization, user_factory, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    user = user_factory(organization=organization, email="a@example.com", password="s3cret-pass!")
    _grant(
        user, "invoices.view", "invoices.create", "invoices.issue",
        "invoice_lines.view", "invoice_lines.create", "payments.view", "payments.create", "receipts.view",
    )
    _login(api_client, "a@example.com", "s3cret-pass!")

    invoice_public_id = _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory)

    partial = api_client.post(
        "/api/v1/payments",
        {"invoice": invoice_public_id, "reference": "PAY-1", "amount_minor": 200_000, "method": "cash"},
        format="json",
    )
    assert partial.status_code == 201
    payment_public_id = partial.json()["data"]["public_id"]

    invoice_after_partial = api_client.get(f"/api/v1/invoices/{invoice_public_id}")
    assert invoice_after_partial.json()["data"]["status"] == "partially_paid"

    # CELERY_TASK_ALWAYS_EAGER runs the receipt task synchronously above.
    receipts = api_client.get(f"/api/v1/receipts?payment_id={payment_public_id}")
    receipt = receipts.json()["data"]["results"][0]
    assert receipt["status"] == "ready"
    assert receipt["file_url"]

    full = api_client.post(
        "/api/v1/payments",
        {"invoice": invoice_public_id, "reference": "PAY-2", "amount_minor": 300_000, "method": "bank_transfer"},
        format="json",
    )
    assert full.status_code == 201

    invoice_after_full = api_client.get(f"/api/v1/invoices/{invoice_public_id}")
    assert invoice_after_full.json()["data"]["status"] == "paid"


@pytest.mark.django_db
def test_generate_receipt_pdf_visible_with_no_ambient_org_context(
    api_client, organization, user_factory, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    """A real Celery worker gets a fresh DB connection with no app.current_org
    GUC set (unlike CELERY_TASK_ALWAYS_EAGER, which reuses the calling
    request's connection). Simulate that by clearing the org context and
    re-running the task the way a genuine worker process would receive it."""
    from apps.finance.models import Receipt
    from apps.finance.tasks.reports import generate_receipt_pdf

    user = user_factory(organization=organization, email="a@example.com", password="s3cret-pass!")
    _grant(
        user, "invoices.view", "invoices.create", "invoices.issue",
        "invoice_lines.view", "invoice_lines.create", "payments.view", "payments.create", "receipts.view",
    )
    _login(api_client, "a@example.com", "s3cret-pass!")

    invoice_public_id = _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory)
    payment = api_client.post(
        "/api/v1/payments",
        {"invoice": invoice_public_id, "reference": "PAY-1", "amount_minor": 200_000, "method": "cash"},
        format="json",
    )
    assert payment.status_code == 201
    receipt = Receipt.objects.get(payment__reference="PAY-1")
    receipt.status = "pending"
    receipt.file_url = ""
    receipt.save(update_fields=["status", "file_url"])

    activate_organization(None)
    generate_receipt_pdf(receipt.id, organization.id)

    activate_organization(organization.id)
    receipt.refresh_from_db()
    assert receipt.status == "ready"
    assert receipt.file_url


@pytest.mark.django_db
def test_payment_rejects_duplicate_reference_and_overpayment(
    api_client, organization, user_factory, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    user = user_factory(organization=organization, email="a@example.com", password="s3cret-pass!")
    _grant(
        user, "invoices.view", "invoices.create", "invoices.issue",
        "invoice_lines.view", "invoice_lines.create", "payments.create",
    )
    _login(api_client, "a@example.com", "s3cret-pass!")

    invoice_public_id = _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory)

    payload = {"invoice": invoice_public_id, "reference": "DUPLICATE-REF", "amount_minor": 100_000, "method": "cash"}
    first = api_client.post("/api/v1/payments", payload, format="json")
    assert first.status_code == 201

    duplicate = api_client.post("/api/v1/payments", {**payload, "amount_minor": 50_000}, format="json")
    assert duplicate.status_code == 409

    overpay = api_client.post(
        "/api/v1/payments",
        {"invoice": invoice_public_id, "reference": "OVERPAY", "amount_minor": 10_000_000, "method": "cash"},
        format="json",
    )
    assert overpay.status_code == 409


@pytest.mark.django_db
def test_refund_reverses_payment_and_ledger(
    api_client, organization, user_factory, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    user = user_factory(organization=organization, email="a@example.com", password="s3cret-pass!")
    _grant(
        user, "invoices.view", "invoices.create", "invoices.issue",
        "invoice_lines.view", "invoice_lines.create", "payments.create",
        "refunds.view", "refunds.create", "accounting_reports.view",
    )
    _login(api_client, "a@example.com", "s3cret-pass!")

    invoice_public_id = _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory)

    payment = api_client.post(
        "/api/v1/payments",
        {"invoice": invoice_public_id, "reference": "PAY-FULL", "amount_minor": 500_000, "method": "cash"},
        format="json",
    )
    payment_public_id = payment.json()["data"]["public_id"]
    assert api_client.get(f"/api/v1/invoices/{invoice_public_id}").json()["data"]["status"] == "paid"

    refund = api_client.post(
        "/api/v1/refunds",
        {"payment": payment_public_id, "amount_minor": 200_000, "reason": "Overcharged"},
        format="json",
    )
    assert refund.status_code == 201

    invoice_after_refund = api_client.get(f"/api/v1/invoices/{invoice_public_id}")
    assert invoice_after_refund.json()["data"]["status"] == "partially_paid"

    balances = {r["code"]: r["balance_minor"] for r in _trial_balance(api_client)["rows"]}
    # invoice 500k, paid 500k in cash, 200k refunded: 200k owed again, 300k cash kept
    assert balances == {"fees_receivable": 200_000, "cash_on_hand": 300_000, "tuition_revenue": -500_000}
    assert _trial_balance(api_client)["is_balanced"] is True

    over_refund = api_client.post(
        "/api/v1/refunds",
        {"payment": payment_public_id, "amount_minor": 400_000, "reason": "Too much"},
        format="json",
    )
    assert over_refund.status_code == 409


@pytest.mark.django_db
def test_finance_app_layer_tenant_isolation(
    organization, other_organization, school_factory, academic_year_factory, term_factory, student_factory,
    invoice_factory,
):
    school_a = school_factory(organization=organization)
    school_b = school_factory(organization=other_organization)
    term_a = term_factory(academic_year=academic_year_factory(school=school_a))
    term_b = term_factory(academic_year=academic_year_factory(school=school_b))
    student_a = student_factory(school=school_a)
    student_b = student_factory(school=school_b)
    invoice_factory(student=student_a, term=term_a, invoice_number="A-1")
    invoice_factory(student=student_b, term=term_b, invoice_number="B-1")

    activate_organization(organization.id)
    visible = Invoice.objects.all()

    assert visible.count() == 1
    assert visible.first().organization_id == organization.id


@pytest.mark.skipif(connection.vendor != "postgresql", reason="append-only trigger is Postgres-only")
@pytest.mark.django_db
def test_ledger_entry_is_append_only_at_db_level(organization, school_factory):
    school = school_factory(organization=organization)
    activate_organization(organization.id)
    entry = LedgerEntry.all_tenants.create(
        organization=organization, school=school, account="cash", debit_minor=100, credit_minor=0,
        currency_code="NGN", ref_type="payment", ref_id=1,
    )

    with pytest.raises(ProgrammingError, match="append-only"):
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE finance_ledger_entry SET debit_minor = %s WHERE id = %s", [999, entry.id]
                )

    with pytest.raises(ProgrammingError, match="append-only"):
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM finance_ledger_entry WHERE id = %s", [entry.id])


# --- posting through the accounting ledger ----------------------------------


@pytest.fixture
def finance_user(api_client, organization, user_factory):
    user = user_factory(organization=organization, email="fin@example.com", password="s3cret-pass!")
    _grant(
        user, "invoices.view", "invoices.create", "invoices.issue", "invoices.update", "invoices.cancel",
        "invoice_lines.view", "invoice_lines.create", "payments.create", "payments.view",
        "refunds.view", "refunds.create", "accounting_reports.view", "accounting_periods.manage",
        "journals.view",
    )
    _login(api_client, "fin@example.com", "s3cret-pass!")
    return user


def _balances(api_client):
    return {r["code"]: r["balance_minor"] for r in _trial_balance(api_client)["rows"]}


@pytest.mark.django_db
def test_non_cash_payment_lands_in_the_bank_account(
    api_client, finance_user, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    invoice = _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory)
    pay = api_client.post(
        "/api/v1/payments",
        {"invoice": invoice, "reference": "TRF-1", "amount_minor": 500_000, "method": "bank_transfer"},
        format="json",
    )
    assert pay.status_code == 201
    assert _balances(api_client) == {"fees_receivable": 0, "bank_main": 500_000, "tuition_revenue": -500_000}


@pytest.mark.django_db
def test_cancelling_an_issued_invoice_reverses_its_journal(
    api_client, finance_user, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    from apps.accounting.models import JournalEntry

    invoice = _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory)
    cancel = api_client.post(f"/api/v1/invoices/{invoice}/cancel")
    assert cancel.status_code == 200, cancel.content
    assert set(_balances(api_client).values()) == {0}
    reversal = JournalEntry.all_tenants.get(source_type="reversal")
    assert reversal.reversal_of.source_event == "invoice.issued"


@pytest.mark.django_db
def test_every_finance_line_carries_the_school_dimension(
    api_client, finance_user, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    from apps.accounting.models import LedgerEntry as AccountingLine

    _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory)
    lines = list(AccountingLine.all_tenants.all())
    assert lines and all(line.school_id == finance_fixture_set["school"].id for line in lines)


@pytest.mark.django_db
def test_closed_period_blocks_issuing_with_409_and_leaves_the_invoice_a_draft(
    api_client, finance_user, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    from datetime import date

    year = date.today().year
    periods = api_client.post("/api/v1/accounting/periods/generate", {"fiscal_year": year}, format="json")
    assert periods.status_code == 201, periods.content
    for p in periods.json()["data"]["results"]:
        api_client.post(f"/api/v1/accounting/periods/{p['public_id']}/close", {}, format="json")

    term = finance_fixture_set["term"]
    fee_structure = fee_structure_factory(term=term)
    fee_item_factory(fee_structure=fee_structure, name="Tuition", amount_minor=100_000)
    created = api_client.post(
        "/api/v1/invoices",
        {"student": str(finance_fixture_set["student"].public_id), "term": str(term.public_id),
         "invoice_number": "INV-LOCK"},
        format="json",
    ).json()["data"]["public_id"]
    api_client.post("/api/v1/invoice-lines",
                    {"invoice": created, "description": "Tuition", "unit_amount_minor": 100_000}, format="json")

    issue = api_client.post(f"/api/v1/invoices/{created}/issue")
    assert issue.status_code == 409
    assert api_client.get(f"/api/v1/invoices/{created}").json()["data"]["status"] == "draft"


@pytest.mark.django_db
def test_discounted_invoice_books_gross_revenue_and_the_discount_separately(
    api_client, finance_user, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    _grant(finance_user, "discounts.create", "discounts.view")
    school, term, student = (finance_fixture_set[k] for k in ("school", "term", "student"))
    discount = api_client.post(
        "/api/v1/discounts",
        {"school": str(school.public_id), "name": "Sibling", "discount_type": "fixed_amount",
         "fixed_amount_minor": 100_000},
        format="json",
    )
    assert discount.status_code == 201, discount.json()
    structure = fee_structure_factory(term=term)
    item = fee_item_factory(fee_structure=structure, name="Tuition", amount_minor=500_000)
    invoice = api_client.post(
        "/api/v1/invoices", {"student": str(student.public_id), "term": str(term.public_id)}, format="json"
    ).json()["data"]["public_id"]
    line = api_client.post(
        "/api/v1/invoice-lines",
        {"invoice": invoice, "fee_item": str(item.public_id), "discount": discount.json()["data"]["public_id"]},
        format="json",
    )
    assert line.status_code == 201, line.json()
    issued = api_client.post(f"/api/v1/invoices/{invoice}/issue")
    assert issued.status_code == 200, issued.json()
    assert issued.json()["data"]["total_minor"] == 400_000

    assert _balances(api_client) == {
        "fees_receivable": 400_000,          # what the student actually owes
        "tuition_revenue": -500_000,         # gross price
        "discounts_scholarships": 100_000,   # contra-revenue
    }
    assert _trial_balance(api_client)["is_balanced"] is True

    pay = api_client.post(
        "/api/v1/payments",
        {"invoice": invoice, "reference": "D-1", "amount_minor": 400_000, "method": "cash"},
        format="json",
    )
    assert pay.status_code == 201, pay.json()
    assert _balances(api_client)["fees_receivable"] == 0

    cancelled = api_client.post(f"/api/v1/invoices/{invoice}/cancel")
    assert cancelled.status_code == 409  # paid invoices cannot be cancelled; ledger untouched
    assert _trial_balance(api_client)["is_balanced"] is True


@pytest.mark.django_db
def test_cancelling_a_discounted_invoice_reverses_the_discount_too(
    api_client, finance_user, finance_fixture_set, fee_structure_factory, fee_item_factory,
):
    _grant(finance_user, "discounts.create", "discounts.view")
    school, term, student = (finance_fixture_set[k] for k in ("school", "term", "student"))
    d = api_client.post(
        "/api/v1/discounts",
        {"school": str(school.public_id), "name": "Staff", "discount_type": "percentage", "percentage": "20"},
        format="json",
    ).json()["data"]["public_id"]
    structure = fee_structure_factory(term=term)
    item = fee_item_factory(fee_structure=structure, name="Tuition", amount_minor=500_000)
    invoice = api_client.post(
        "/api/v1/invoices", {"student": str(student.public_id), "term": str(term.public_id)}, format="json"
    ).json()["data"]["public_id"]
    api_client.post("/api/v1/invoice-lines", {"invoice": invoice, "fee_item": str(item.public_id), "discount": d}, format="json")
    assert api_client.post(f"/api/v1/invoices/{invoice}/issue").status_code == 200
    assert _balances(api_client)["discounts_scholarships"] == 100_000
    assert api_client.post(f"/api/v1/invoices/{invoice}/cancel").status_code == 200
    assert set(_balances(api_client).values()) == {0}
