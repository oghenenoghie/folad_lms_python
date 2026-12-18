"""Income statement and balance sheet."""
import pytest

from tests.api.test_accounting_api import PW, _grant, _login, ALL_PERMS  # noqa: F401  (fixtures reuse)
from tests.api.test_accounting_api import finance, seeded  # noqa: F401

BASE = "/api/v1/accounting"


def _post(client, lines, entry_date, description="t"):
    r = client.post(f"{BASE}/journals", {"entry_date": entry_date, "description": description, "lines": lines}, format="json")
    assert r.status_code == 201, r.json()
    return r.json()["data"]


def _bs(client, as_of):
    r = client.get(f"{BASE}/reports/balance-sheet", {"as_of": as_of})
    assert r.status_code == 200, r.json()
    return r.json()["data"]


def _is(client, a, b):
    r = client.get(f"{BASE}/reports/income-statement", {"date_from": a, "date_to": b})
    assert r.status_code == 200, r.json()
    return r.json()["data"]


@pytest.fixture
def activity(seeded):  # noqa: F811
    c = seeded
    # opening capital
    _post(c, [{"account": "cash_on_hand", "debit_minor": 1_000_000}, {"account": "owners_equity", "credit_minor": 1_000_000}], "2026-01-01")
    # fee billed and part paid
    _post(c, [{"account": "fees_receivable", "debit_minor": 500_000}, {"account": "tuition_revenue", "credit_minor": 500_000}], "2026-01-10")
    _post(c, [{"account": "cash_on_hand", "debit_minor": 200_000}, {"account": "fees_receivable", "credit_minor": 200_000}], "2026-01-20")
    # an expense in a later month
    _post(c, [{"account": "gateway_charges", "debit_minor": 30_000}, {"account": "cash_on_hand", "credit_minor": 30_000}], "2026-02-05")
    return c


@pytest.mark.django_db
def test_income_statement_totals_and_period_filter(activity):
    jan = _is(activity, "2026-01-01", "2026-01-31")
    assert jan["total_revenue_minor"] == 500_000
    assert jan["total_expenses_minor"] == 0
    assert jan["net_income_minor"] == 500_000
    both = _is(activity, "2026-01-01", "2026-02-28")
    assert both["total_expenses_minor"] == 30_000
    assert both["net_income_minor"] == 470_000
    assert both["revenue"][0]["amount_minor"] == 500_000  # positive natural sign
    feb = _is(activity, "2026-02-01", "2026-02-28")
    assert feb["total_revenue_minor"] == 0 and feb["net_income_minor"] == -30_000


@pytest.mark.django_db
def test_balance_sheet_balances_at_every_date_and_shows_current_earnings(activity):
    for as_of in ("2026-01-01", "2026-01-10", "2026-01-31", "2026-02-28"):
        assert _bs(activity, as_of)["is_balanced"] is True
    feb = _bs(activity, "2026-02-28")
    assert feb["total_assets_minor"] == 1_000_000 + 500_000 - 30_000
    assert feb["current_earnings_minor"] == 470_000
    assert feb["total_equity_minor"] == 1_000_000 + 470_000
    assert feb["total_liabilities_minor"] == 0
    assert _bs(activity, "2026-01-01")["current_earnings_minor"] == 0


@pytest.mark.django_db
def test_statement_validation(activity):
    assert activity.get(f"{BASE}/reports/balance-sheet").status_code == 400
    assert activity.get(f"{BASE}/reports/income-statement", {"date_from": "2026-01-01"}).status_code == 400
    assert activity.get(f"{BASE}/reports/income-statement", {"date_from": "2026-03-01", "date_to": "2026-01-01"}).status_code == 400
    assert activity.get(f"{BASE}/reports/balance-sheet", {"as_of": "nope"}).status_code == 400


@pytest.mark.django_db
def test_statements_require_permission(api_client, organization, user_factory):
    user_factory(organization=organization, email="none2@example.com", password=PW)
    _login(api_client, "none2@example.com")
    assert api_client.get(f"{BASE}/reports/balance-sheet", {"as_of": "2026-01-01"}).status_code == 403
    assert api_client.get(f"{BASE}/reports/income-statement", {"date_from": "2026-01-01", "date_to": "2026-01-31"}).status_code == 403


@pytest.mark.django_db
def test_statements_are_tenant_isolated(activity, api_client, other_organization, user_factory):
    other = user_factory(organization=other_organization, email="other@example.com", password=PW)
    _grant(other, *ALL_PERMS)
    _login(api_client, "other@example.com")
    data = api_client.get(f"{BASE}/reports/balance-sheet", {"as_of": "2026-12-31"}).json()["data"]
    assert data["total_assets_minor"] == 0 and data["assets"] == []
