import pytest
from rest_framework.test import APIClient

from apps.finance.models import Invoice
from tests.api.test_finance_crud import _grant, _issued_invoice, _login, finance_fixture_set  # noqa: F401

PW = "s3cret-pass!"
PERMS = ("invoices.view", "invoices.create", "invoices.issue", "invoice_lines.view", "invoice_lines.create")


@pytest.fixture
def issued(api_client, organization, user_factory, finance_fixture_set, fee_structure_factory, fee_item_factory):
    user = user_factory(organization=organization, email="a@example.com", password=PW)
    _grant(user, *PERMS)
    _login(api_client, "a@example.com", PW)
    invoice_id = _issued_invoice(api_client, finance_fixture_set, fee_structure_factory, fee_item_factory)
    data = api_client.get(f"/api/v1/invoices/{invoice_id}").json()["data"]
    return invoice_id, data


@pytest.mark.django_db
def test_draft_has_no_token_and_issued_has_one(api_client, issued, finance_fixture_set):
    invoice_id, data = issued
    assert data["verification_token"].startswith(invoice_id + ".")
    draft = api_client.post(
        "/api/v1/invoices",
        {"student": str(finance_fixture_set["student"].public_id), "term": str(finance_fixture_set["term"].public_id)},
        format="json",
    ).json()["data"]
    assert draft["verification_token"] is None


@pytest.mark.django_db
def test_anonymous_scan_verifies_and_hides_the_student_name(issued):
    _, data = issued
    anon = APIClient()
    resp = anon.get(f"/api/v1/invoices/verify/{data['verification_token']}")
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["authentic"] is True
    assert body["invoice_number"] == "INV-1001"
    assert body["total_minor"] == 500_000
    assert body["student_initials"] == "A. D."
    assert "Alex" not in resp.content.decode() and "Doe" not in resp.content.decode()


@pytest.mark.django_db
def test_forged_signature_and_garbage_are_rejected(issued):
    invoice_id, data = issued
    anon = APIClient()
    assert anon.get(f"/api/v1/invoices/verify/{invoice_id}.AAAAAAAAAAAAAAAAAAAAAA").status_code == 409
    assert anon.get("/api/v1/invoices/verify/not-a-token").status_code == 404
    assert anon.get("/api/v1/invoices/verify/00000000-0000-0000-0000-000000000000.abc").status_code == 404


@pytest.mark.django_db
def test_changing_the_amount_or_number_after_issue_breaks_the_qr(issued):
    invoice_id, data = issued
    token = data["verification_token"]
    inv = Invoice.all_tenants.get(public_id=invoice_id)
    inv.total_minor = 400_000
    inv.save(update_fields=["total_minor"])
    assert APIClient().get(f"/api/v1/invoices/verify/{token}").status_code == 409
    inv.total_minor = 500_000
    inv.invoice_number = "INV-9999"
    inv.save(update_fields=["total_minor", "invoice_number"])
    assert APIClient().get(f"/api/v1/invoices/verify/{token}").status_code == 409


@pytest.mark.django_db
def test_a_draft_never_verifies_even_with_a_valid_looking_token(api_client, issued):
    invoice_id, data = issued
    inv = Invoice.all_tenants.get(public_id=invoice_id)
    inv.status = "draft"
    inv.save(update_fields=["status"])
    assert APIClient().get(f"/api/v1/invoices/verify/{data['verification_token']}").status_code == 404
