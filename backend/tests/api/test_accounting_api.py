import pytest

from apps.accounts.models import Permission, Role, RolePermission, UserRole

ALL_PERMS = [
    "chart_accounts.view", "chart_accounts.manage", "accounting_mappings.manage",
    "accounting_periods.view", "accounting_periods.manage",
    "journals.view", "journals.post", "journals.reverse", "accounting_reports.view",
]
PW = "s3cret-pass!"


def _grant(user, *codes):
    role = Role.objects.create(name=f"R_{user.pk}_{len(codes)}_{codes[0] if codes else 'x'}"[:100], label="Test")
    for code in codes:
        RolePermission.objects.create(role=role, permission=Permission.objects.get(code=code))
    UserRole.objects.create(user=user, role=role)


def _login(client, email):
    token = client.post("/api/v1/auth/login", {"email": email, "password": PW}, format="json").json()["data"]["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


@pytest.fixture
def finance(api_client, organization, user_factory):
    user = user_factory(organization=organization, email="fin@example.com", password=PW)
    _grant(user, *ALL_PERMS)
    return _login(api_client, "fin@example.com")


@pytest.fixture
def seeded(finance):
    assert finance.post("/api/v1/accounting/accounts/seed", {}, format="json").status_code == 201
    return finance


def _journal(client, amount=500_000, entry_date="2026-01-15", **extra):
    body = {
        "entry_date": entry_date,
        "description": "manual",
        "lines": [
            {"account": "fees_receivable", "debit_minor": amount},
            {"account": "tuition_revenue", "credit_minor": amount},
        ],
        **extra,
    }
    return client.post("/api/v1/accounting/journals", body, format="json")


@pytest.mark.django_db
def test_every_endpoint_is_403_without_permission(api_client, organization, user_factory):
    user_factory(organization=organization, email="none@example.com", password=PW)
    _login(api_client, "none@example.com")
    zero = "00000000-0000-0000-0000-000000000000"
    gets = ["accounts", "accounts/template", "posting-mappings", "periods", "journals",
            f"journals/{zero}", f"accounts/{zero}", f"accounts/{zero}/ledger", "reports/trial-balance"]
    posts = ["accounts", "accounts/seed", "periods/generate", "journals",
             f"periods/{zero}/close", f"periods/{zero}/reopen", f"journals/{zero}/reverse"]
    for path in gets:
        assert api_client.get(f"/api/v1/accounting/{path}").status_code == 403, path
    for path in posts:
        assert api_client.post(f"/api/v1/accounting/{path}", {}, format="json").status_code == 403, path
    assert api_client.put("/api/v1/accounting/posting-mappings", {}, format="json").status_code == 403


@pytest.mark.django_db
def test_view_permission_cannot_post(api_client, organization, user_factory):
    user = user_factory(organization=organization, email="v@example.com", password=PW)
    _grant(user, "journals.view", "chart_accounts.view")
    _login(api_client, "v@example.com")
    assert api_client.get("/api/v1/accounting/journals").status_code == 200
    assert _journal(api_client).status_code == 403
    assert api_client.post("/api/v1/accounting/accounts/seed", {}, format="json").status_code == 403


@pytest.mark.django_db
def test_seed_is_idempotent_and_list_has_envelope(finance):
    first = finance.post("/api/v1/accounting/accounts/seed", {}, format="json")
    assert first.status_code == 201 and first.json()["data"]["count"] > 0
    again = finance.post("/api/v1/accounting/accounts/seed", {}, format="json")
    assert again.status_code == 200 and again.json()["data"]["count"] == 0
    listing = finance.get("/api/v1/accounting/accounts").json()
    assert listing["success"] is True
    rows = listing["data"]["results"] if isinstance(listing["data"], dict) else listing["data"]
    assert rows and "organization" not in rows[0] and "id" not in rows[0]


@pytest.mark.django_db
def test_template_flags_pending_review(finance):
    data = finance.get("/api/v1/accounting/accounts/template").json()["data"]
    assert data["review_status"] == "pending_accountant_review"
    assert data["accounts"]


@pytest.mark.django_db
def test_create_account_and_no_delete(seeded):
    created = seeded.post(
        "/api/v1/accounting/accounts", {"name": "Uniform Sales", "category": "revenue"}, format="json"
    )
    assert created.status_code == 201, created.content
    pid = created.json()["data"]["public_id"]
    assert seeded.delete(f"/api/v1/accounting/accounts/{pid}").status_code == 405
    bad = seeded.post("/api/v1/accounting/accounts", {"name": "X", "category": "nonsense"}, format="json")
    assert bad.status_code == 400


@pytest.mark.django_db
def test_manual_journal_post_get_and_trial_balance(seeded):
    posted = _journal(seeded)
    assert posted.status_code == 201, posted.content
    data = posted.json()["data"]
    assert data["total_minor"] == 500_000 and len(data["lines"]) == 2
    assert seeded.get(f"/api/v1/accounting/journals/{data['public_id']}").status_code == 200
    tb = seeded.get("/api/v1/accounting/reports/trial-balance?as_of=2026-12-31").json()["data"]
    assert tb["is_balanced"] is True
    assert tb["total_debit_minor"] == tb["total_credit_minor"] == 500_000


@pytest.mark.django_db
def test_unbalanced_and_unknown_account_are_400(seeded):
    unbalanced = seeded.post("/api/v1/accounting/journals", {
        "entry_date": "2026-01-15", "description": "x",
        "lines": [{"account": "fees_receivable", "debit_minor": 100},
                  {"account": "tuition_revenue", "credit_minor": 90}],
    }, format="json")
    assert unbalanced.status_code == 400
    unknown = seeded.post("/api/v1/accounting/journals", {
        "entry_date": "2026-01-15", "description": "x",
        "lines": [{"account": "nope", "debit_minor": 100}, {"account": "tuition_revenue", "credit_minor": 100}],
    }, format="json")
    assert unknown.status_code == 400


@pytest.mark.django_db
def test_client_cannot_forge_a_system_source_type(seeded):
    forged = seeded.post("/api/v1/accounting/journals", {
        "source_type": "fee_payment", "entry_date": "2026-01-15", "description": "x",
        "lines": [{"account": "fees_receivable", "debit_minor": 1}, {"account": "tuition_revenue", "credit_minor": 1}],
    }, format="json")
    assert forged.status_code == 400


@pytest.mark.django_db
def test_reverse_then_second_reverse_is_rejected(seeded):
    pid = _journal(seeded).json()["data"]["public_id"]
    body = {"reversal_date": "2026-01-20", "reason": "posted in error"}
    ok = seeded.post(f"/api/v1/accounting/journals/{pid}/reverse", body, format="json")
    assert ok.status_code == 201, ok.content
    assert ok.json()["data"]["reversal_of"] == pid
    again = seeded.post(f"/api/v1/accounting/journals/{pid}/reverse", body, format="json")
    assert again.status_code in (400, 409)
    tb = seeded.get("/api/v1/accounting/reports/trial-balance").json()["data"]
    assert tb["is_balanced"] is True
    assert tb["total_debit_minor"] == 1_000_000  # original + mirror both stay in the ledger


@pytest.mark.django_db
def test_closed_period_blocks_posting_with_409_and_reopen_needs_reason(seeded):
    periods = seeded.post("/api/v1/accounting/periods/generate", {"fiscal_year": 2026}, format="json")
    assert periods.status_code == 201
    jan = next(p for p in periods.json()["data"]["results"] if p["period_number"] == 1)
    assert seeded.post(f"/api/v1/accounting/periods/{jan['public_id']}/close", {}, format="json").status_code == 200
    assert _journal(seeded, entry_date="2026-01-15").status_code == 409
    short = seeded.post(f"/api/v1/accounting/periods/{jan['public_id']}/reopen", {"reason": "x"}, format="json")
    assert short.status_code in (400,)
    reopened = seeded.post(
        f"/api/v1/accounting/periods/{jan['public_id']}/reopen", {"reason": "late invoice correction"}, format="json"
    )
    assert reopened.status_code == 200
    assert _journal(seeded, entry_date="2026-01-15").status_code == 201


@pytest.mark.django_db
def test_mapping_update_type_guard(seeded):
    mappings = seeded.get("/api/v1/accounting/posting-mappings").json()["data"]["mappings"]
    assert any(m["role"] == "FEES_RECEIVABLE" and m["account"] for m in mappings)
    accounts = seeded.get("/api/v1/accounting/accounts?page_size=500").json()["data"]
    rows = accounts["results"] if "results" in accounts else accounts
    revenue = next(a for a in rows if a["code"] == "tuition_revenue")
    wrong = seeded.put("/api/v1/accounting/posting-mappings",
                       {"role": "FEES_RECEIVABLE", "account": revenue["public_id"]}, format="json")
    assert wrong.status_code == 400


@pytest.mark.django_db
def test_tenant_isolation_over_http(
    api_client, organization, other_organization, user_factory, seeded
):
    pid = _journal(seeded).json()["data"]["public_id"]
    other = user_factory(organization=other_organization, email="o@example.com", password=PW)
    _grant(other, *ALL_PERMS)
    from rest_framework.test import APIClient

    client = _login(APIClient(), "o@example.com")
    assert client.get(f"/api/v1/accounting/journals/{pid}").status_code == 404
    assert client.post(f"/api/v1/accounting/journals/{pid}/reverse",
                       {"reversal_date": "2026-01-20", "reason": "attack attempt"}, format="json").status_code == 404
    listing = client.get("/api/v1/accounting/journals").json()["data"]
    rows = listing["results"] if isinstance(listing, dict) and "results" in listing else listing
    assert rows == []
    assert client.get("/api/v1/accounting/reports/trial-balance").json()["data"]["rows"] == []
