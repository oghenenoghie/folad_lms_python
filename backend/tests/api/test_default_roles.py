"""Every new login linked to a school record gets a role, so it can reach
what it is meant to without an administrator wiring permissions by hand."""
import pytest

from apps.accounts.models import Role, UserRole


def _roles(user):
    return set(UserRole.objects.filter(user=user).values_list("role__name", flat=True))


@pytest.fixture
def login(organization, user_factory):
    return lambda email: user_factory(organization=organization, email=email, password="s3cret-pass!")


@pytest.mark.django_db
def test_linking_a_record_assigns_the_matching_role(
    organization, school_factory, student_factory, guardian_factory, staff_factory, teacher_factory, login,
):
    school = school_factory(organization=organization)
    student, parent, office, teacher = (login(f"{n}@example.com") for n in ("s", "p", "o", "t"))
    student_factory(school=school, user=student)
    guardian_factory(organization=organization, user=parent)
    staff_factory(school=school, user=office)
    teacher_factory(staff=staff_factory(school=school, employee_number="EMP-002", user=teacher))

    assert [_roles(u) for u in (student, parent, office, teacher)] == [
        {"STUDENT"}, {"PARENT"}, {"STAFF"}, {"STAFF", "TEACHER"},
    ]


@pytest.mark.django_db
def test_an_administrators_choice_of_role_is_left_alone(organization, school_factory, staff_factory, login):
    user = login("bursar@example.com")
    UserRole.objects.create(user=user, role=Role.objects.create(name="BURSAR", label="Bursar"))
    staff_factory(school=school_factory(organization=organization), user=user)
    assert _roles(user) == {"BURSAR"}


@pytest.mark.django_db
def test_unlinking_a_student_login_removes_its_role(organization, school_factory, student_factory, login):
    user = login("s@example.com")
    student = student_factory(school=school_factory(organization=organization), user=user)
    student.user = None
    student.save(update_fields=["user"])
    assert _roles(user) == set()


@pytest.mark.django_db
def test_family_role_without_a_linked_record_sees_no_records(
    api_client, organization, school_factory, student_factory, login,
):
    student_factory(school=school_factory(organization=organization))
    user = login("stray@example.com")
    UserRole.objects.create(user=user, role=Role.objects.get(name="STUDENT"))
    resp = api_client.post(
        "/api/v1/auth/login", {"email": user.email, "password": "s3cret-pass!"}, format="json"
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.json()['data']['access']}")
    listed = api_client.get("/api/v1/students")
    assert listed.status_code == 200
    assert listed.json()["data"]["results"] == []
