"""Year-end close."""
import pytest

from apps.accounting.models import JournalEntry
from tests.api.test_accounting_api import PW, _grant, _login  # noqa: F401
from tests.api.test_accounting_api import finance, seeded  # noqa: F401

BASE = "/api/v1/accounting"


def _post(c, lines, entry_date):
    r = c.post(f"{BASE}/journals", {"entry_date": entry_date, "description": "t", "lines": lines}, format="json")
    assert r.status_code == 201, r.json()


@pytest.fixture
def year(seeded):  # noqa: F811
    c = seeded
    assert c.post(f"{BASE}/periods/generate", {"fiscal_year": 2026}, format="json").status_code == 201
    _post(c, [{"account": "cash_on_hand", "debit_minor": 1_000_000}, {"account": "owners_equity", "credit_minor": 1_000_000}], "2026-01-02")
    _post(c, [{"account": "fees_receivable", "debit_minor": 500_000}, {"account": "tuition_revenue", "credit_minor": 500_000}], "2026-02-10")
    _post(c, [{"account": "gateway_charges", "debit_minor": 30_000}, {"account": "cash_on_hand", "credit_minor": 30_000}], "2026-03-05")
    return c


def _tb(c):
    return {r["code"]: r for r in c.get(f"{BASE}/reports/trial-balance").json()["data"]["rows"]}


@pytest.mark.django_db
def test_close_zeroes_pnl_into_retained_earnings_and_stays_balanced(year):
    r = year.post(f"{BASE}/periods/close-year", {"fiscal_year": 2026}, format="json")
    assert r.status_code == 201, r.json()
    assert r.json()["data"]["entry_date"] == "2026-12-31"
    tb = _tb(year)
    assert "tuition_revenue" not in tb or tb["tuition_revenue"]["balance_minor"] == 0
    assert "gateway_charges" not in tb or tb["gateway_charges"]["balance_minor"] == 0
    assert tb["retained_earnings"]["credit_minor"] - tb["retained_earnings"]["debit_minor"] == 470_000
    assert year.get(f"{BASE}/reports/trial-balance").json()["data"]["is_balanced"] is True

    bs = year.get(f"{BASE}/reports/balance-sheet", {"as_of": "2026-12-31"}).json()["data"]
    assert bs["is_balanced"] is True
    assert bs["current_earnings_minor"] == 0  # now sitting in retained earnings
    assert bs["total_equity_minor"] == 1_470_000


@pytest.mark.django_db
def test_income_statement_still_reports_a_closed_year(year):
    year.post(f"{BASE}/periods/close-year", {"fiscal_year": 2026}, format="json")
    inc = year.get(f"{BASE}/reports/income-statement", {"date_from": "2026-01-01", "date_to": "2026-12-31"}).json()["data"]
    assert inc["total_revenue_minor"] == 500_000
    assert inc["net_income_minor"] == 470_000


@pytest.mark.django_db
def test_close_runs_once_per_year(year):
    assert year.post(f"{BASE}/periods/close-year", {"fiscal_year": 2026}, format="json").status_code == 201
    again = year.post(f"{BASE}/periods/close-year", {"fiscal_year": 2026}, format="json")
    assert again.status_code == 409
    assert JournalEntry.all_tenants.filter(source_type="year_end_close").count() == 1


@pytest.mark.django_db
def test_close_refused_without_periods_without_activity_or_after_last_period_closed(seeded, year):  # noqa: F811
    c = year
    assert c.post(f"{BASE}/periods/close-year", {"fiscal_year": 2031}, format="json").status_code == 400
    assert c.post(f"{BASE}/periods/close-year", {"fiscal_year": 1800}, format="json").status_code == 400
    periods = c.get(f"{BASE}/periods").json()["data"]["results"]
    last = max(periods, key=lambda p: p["period_number"])
    assert c.post(f"{BASE}/periods/{last['public_id']}/close", {}, format="json").status_code == 200
    r = c.post(f"{BASE}/periods/close-year", {"fiscal_year": 2026}, format="json")
    assert r.status_code == 400 and "already closed" in str(r.json())
    assert JournalEntry.all_tenants.filter(source_type="year_end_close").count() == 0


@pytest.mark.django_db
def test_year_without_pnl_activity_is_refused(seeded):  # noqa: F811
    seeded.post(f"{BASE}/periods/generate", {"fiscal_year": 2027}, format="json")
    r = seeded.post(f"{BASE}/periods/close-year", {"fiscal_year": 2027}, format="json")
    assert r.status_code == 400 and "no revenue or expense" in str(r.json())


@pytest.mark.django_db
def test_api_cannot_forge_a_year_end_close_journal(year):
    r = year.post(
        f"{BASE}/journals",
        {"source_type": "year_end_close", "entry_date": "2026-12-31", "description": "x",
         "lines": [{"account": "cash_on_hand", "debit_minor": 1}, {"account": "owners_equity", "credit_minor": 1}]},
        format="json",
    )
    assert r.status_code == 400


@pytest.mark.django_db
def test_close_keeps_school_dimension(year, school_factory, organization):
    school = school_factory(organization=organization, name="North", code="NO")
    year.post(f"{BASE}/periods/generate", {"fiscal_year": 2028}, format="json")
    _post(year, [{"account": "fees_receivable", "debit_minor": 90_000, "school": str(school.public_id)},
                 {"account": "tuition_revenue", "credit_minor": 90_000, "school": str(school.public_id)}], "2028-02-01")
    assert year.post(f"{BASE}/periods/close-year", {"fiscal_year": 2028}, format="json").status_code == 201
    bs = year.get(f"{BASE}/reports/balance-sheet", {"as_of": "2028-12-31", "school_id": str(school.public_id)}).json()["data"]
    assert bs["is_balanced"] is True
    assert bs["total_equity_minor"] == 90_000 and bs["current_earnings_minor"] == 0
