"""Maker-checker for manual journals."""
import pytest
from django.db import IntegrityError, transaction

from apps.accounting.models import JournalDraft, JournalEntry
from tests.api.test_accounting_api import PW, _grant, _login
from tests.api.test_accounting_api import finance, seeded  # noqa: F401

BASE = "/api/v1/accounting"
MAKER = ["chart_accounts.manage", "journals.draft", "journals.view"]
CHECKER = ["journals.approve", "journals.view", "accounting_reports.view"]


def _body(amount=250_000, entry_date="2026-03-10"):
    return {
        "entry_date": entry_date,
        "description": "accrual",
        "lines": [
            {"account": "fees_receivable", "debit_minor": amount},
            {"account": "tuition_revenue", "credit_minor": amount},
        ],
    }


@pytest.fixture
def team(api_client, organization, user_factory):
    """seeded chart + maker/checker users. Returns (maker_user, checker_user, make_client)."""
    from rest_framework.test import APIClient

    boss = user_factory(organization=organization, email="boss@example.com", password=PW)
    _grant(boss, "chart_accounts.manage")
    c = _login(APIClient(), "boss@example.com")
    assert c.post(f"{BASE}/accounts/seed", {}, format="json").status_code == 201
    maker = user_factory(organization=organization, email="maker@example.com", password=PW)
    _grant(maker, *MAKER)
    checker = user_factory(organization=organization, email="checker@example.com", password=PW)
    _grant(checker, *CHECKER)

    def client(email):
        return _login(APIClient(), email)

    return maker, checker, client


@pytest.mark.django_db
def test_draft_writes_nothing_to_the_ledger_until_a_different_user_approves(team):
    maker, checker, client = team
    mc, cc = client("maker@example.com"), client("checker@example.com")
    r = mc.post(f"{BASE}/journal-drafts", _body(), format="json")
    assert r.status_code == 201, r.json()
    draft_id = r.json()["data"]["public_id"]
    assert JournalEntry.all_tenants.count() == 0

    r = cc.post(f"{BASE}/journal-drafts/{draft_id}/approve", {}, format="json")
    assert r.status_code == 201, r.json()
    assert JournalEntry.all_tenants.count() == 1
    journal = JournalEntry.all_tenants.get()
    assert journal.created_by_id == maker.pk  # posted as the maker
    draft = JournalDraft.all_tenants.get()
    assert draft.status == "approved" and draft.decided_by_id == checker.pk and draft.journal_id == journal.pk

    tb = cc.get(f"{BASE}/reports/trial-balance").json()["data"]
    assert tb["total_debit_minor"] == 250_000 and tb["is_balanced"] is True


@pytest.mark.django_db
def test_maker_cannot_approve_their_own_draft_even_with_the_permission(team, organization):
    maker, _, client = team
    _grant(maker, "journals.approve")
    mc = client("maker@example.com")
    draft_id = mc.post(f"{BASE}/journal-drafts", _body(), format="json").json()["data"]["public_id"]
    r = mc.post(f"{BASE}/journal-drafts/{draft_id}/approve", {}, format="json")
    assert r.status_code == 400 and "drafted it" in r.json()["message"].lower() + str(r.json())
    assert JournalEntry.all_tenants.count() == 0
    assert JournalDraft.all_tenants.get().status == "pending"


@pytest.mark.django_db
def test_db_refuses_a_self_approved_row_even_if_the_service_is_bypassed(team):
    maker, _, client = team
    client("maker@example.com").post(f"{BASE}/journal-drafts", _body(), format="json")
    draft = JournalDraft.all_tenants.get()
    with pytest.raises(IntegrityError), transaction.atomic():
        JournalDraft.all_tenants.filter(pk=draft.pk).update(
            status="approved", decided_by=maker, decided_at="2026-03-10T00:00:00Z"
        )


@pytest.mark.django_db
def test_approving_twice_posts_once(team):
    _, _, client = team
    mc, cc = client("maker@example.com"), client("checker@example.com")
    draft_id = mc.post(f"{BASE}/journal-drafts", _body(), format="json").json()["data"]["public_id"]
    assert cc.post(f"{BASE}/journal-drafts/{draft_id}/approve", {}, format="json").status_code == 201
    again = cc.post(f"{BASE}/journal-drafts/{draft_id}/approve", {}, format="json")
    assert again.status_code == 400
    assert JournalEntry.all_tenants.count() == 1


@pytest.mark.django_db
def test_reject_needs_a_reason_and_blocks_approval(team):
    _, _, client = team
    mc, cc = client("maker@example.com"), client("checker@example.com")
    draft_id = mc.post(f"{BASE}/journal-drafts", _body(), format="json").json()["data"]["public_id"]
    assert cc.post(f"{BASE}/journal-drafts/{draft_id}/reject", {}, format="json").status_code == 400
    r = cc.post(f"{BASE}/journal-drafts/{draft_id}/reject", {"reason": "wrong account"}, format="json")
    assert r.status_code == 200 and r.json()["data"]["status"] == "rejected"
    assert cc.post(f"{BASE}/journal-drafts/{draft_id}/approve", {}, format="json").status_code == 400
    assert JournalEntry.all_tenants.count() == 0


@pytest.mark.django_db
def test_invalid_drafts_are_refused_at_submission(team):
    _, _, client = team
    mc = client("maker@example.com")
    unbalanced = _body()
    unbalanced["lines"][1]["credit_minor"] = 1
    assert mc.post(f"{BASE}/journal-drafts", unbalanced, format="json").status_code == 400
    unknown = _body()
    unknown["lines"][0]["account"] = "nope"
    assert mc.post(f"{BASE}/journal-drafts", unknown, format="json").status_code == 400
    assert JournalDraft.all_tenants.count() == 0


@pytest.mark.django_db
def test_closed_period_is_enforced_at_approval_time(team, organization, user_factory):
    from rest_framework.test import APIClient

    maker, _, client = team
    _grant(maker, "accounting_periods.manage")  # extra grant just to build periods
    boss = user_factory(organization=organization, email="p@example.com", password=PW)
    _grant(boss, "accounting_periods.manage", "accounting_periods.view")
    pc = _login(APIClient(), "p@example.com")
    pc.post(f"{BASE}/periods/generate", {"fiscal_year": 2026}, format="json")
    mc, cc = client("maker@example.com"), client("checker@example.com")
    draft_id = mc.post(f"{BASE}/journal-drafts", _body(entry_date="2026-03-10"), format="json").json()["data"]["public_id"]
    march = [p for p in pc.get(f"{BASE}/periods").json()["data"]["results"] if p["name"] == "2026-03"][0]
    assert pc.post(f"{BASE}/periods/{march['public_id']}/close", {}, format="json").status_code == 200
    r = cc.post(f"{BASE}/journal-drafts/{draft_id}/approve", {}, format="json")
    assert r.status_code == 409
    assert JournalDraft.all_tenants.get().status == "pending"


@pytest.mark.django_db
def test_permissions_and_tenant_isolation(team, api_client, other_organization, user_factory):
    _, _, client = team
    draft_id = client("maker@example.com").post(f"{BASE}/journal-drafts", _body(), format="json").json()["data"]["public_id"]
    # checker cannot draft, maker cannot approve
    assert client("checker@example.com").post(f"{BASE}/journal-drafts", _body(), format="json").status_code == 403
    assert client("maker@example.com").post(f"{BASE}/journal-drafts/{draft_id}/approve", {}, format="json").status_code == 403
    # another tenant's approver can neither see nor approve it
    other = user_factory(organization=other_organization, email="x@example.com", password=PW)
    _grant(other, "journals.approve", "journals.view")
    xc = _login(api_client, "x@example.com")
    assert xc.get(f"{BASE}/journal-drafts/{draft_id}").status_code == 404
    assert xc.post(f"{BASE}/journal-drafts/{draft_id}/approve", {}, format="json").status_code == 404
    assert xc.get(f"{BASE}/journal-drafts").json()["data"]["results"] == []


@pytest.mark.django_db
def test_draft_table_has_row_level_security_forced():
    from django.db import connection

    with connection.cursor() as cur:
        cur.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = 'accounting_journal_draft'"
        )
        assert cur.fetchone() == (True, True)
