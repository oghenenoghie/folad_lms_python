import pytest

from apps.accounts.models import UserRole


def _login(api_client, email, password="s3cret-pass!"):
    resp = api_client.post("/api/v1/auth/login", {"email": email, "password": password}, format="json")
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.json()['data']['access']}")


@pytest.fixture
def records(organization, school_factory, staff_factory, guardian_factory, user_factory):
    user_factory(organization=organization, email="admin@example.com", password="s3cret-pass!", is_superuser=True)
    user_factory(organization=organization, email="office@example.com", password="s3cret-pass!")
    return {
        "staff": staff_factory(school=school_factory(organization=organization)),
        "guardians": guardian_factory(organization=organization, email="Mum@Example.com"),
    }


@pytest.mark.django_db
@pytest.mark.parametrize("resource,role", [("staff", "STAFF"), ("guardians", "PARENT")])
def test_superuser_creates_a_working_login_once(api_client, records, resource, role):
    record = records[resource]
    url = f"/api/v1/{resource}/{record.public_id}/login"
    _login(api_client, "admin@example.com")

    created = api_client.post(url)
    assert created.status_code == 201, created.content
    data = created.json()["data"]
    assert api_client.post(url).status_code == 409

    record.refresh_from_db()
    assert list(UserRole.objects.filter(user=record.user).values_list("role__name", flat=True)) == [role]
    api_client.credentials()
    _login(api_client, data["email"], data["generated_password"])
    assert api_client.get("/api/v1/auth/me").status_code == 200


@pytest.mark.django_db
def test_an_email_already_in_use_is_refused(api_client, records):
    records["staff"].email = "office@example.com"
    records["staff"].save(update_fields=["email"])
    _login(api_client, "admin@example.com")
    assert api_client.post(f"/api/v1/staff/{records['staff'].public_id}/login").status_code == 409


@pytest.mark.django_db
def test_only_superusers_can_create_logins(api_client, records):
    _login(api_client, "office@example.com")
    assert api_client.post(f"/api/v1/staff/{records['staff'].public_id}/login").status_code == 403
