"""Students and parents hold ordinary view permissions, which RBAC applies
across the whole organisation. apps.accounts.portal narrows them to their
own records and closes every route it doesn't list."""
import pytest
from django.urls import get_resolver

from apps.accounts import portal
from apps.accounts.models import Permission, Role, RolePermission, UserRole
from apps.core.generics import TenantAPIView

# Every permission, so only the portal rules can be what refuses a request.


def _grant_everything(user):
    role = Role.objects.create(name=f"EVERYTHING_{user.pk}", label="Everything")
    RolePermission.objects.bulk_create(
        [RolePermission(role=role, permission=p) for p in Permission.objects.all()]
    )
    UserRole.objects.create(user=user, role=role)


def _login(api_client, user):
    resp = api_client.post(
        "/api/v1/auth/login", {"email": user.email, "password": "s3cret-pass!"}, format="json"
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.json()['data']['access']}")


def _ids(response):
    assert response.status_code == 200, response.content
    return {row["public_id"] for row in response.json()["data"]["results"]}


@pytest.fixture
def family(
    organization, user_factory, guardian_factory, guardian_student_factory, report_card_fixture_set,
    student_factory, enrollment_factory, attendance_factory, assessment_factory, result_factory,
    invoice_factory, assignment_factory, assignment_submission_factory, question_factory,
    question_option_factory, announcement_factory,
):
    fs = report_card_fixture_set
    own = fs["student"]
    other = student_factory(school=fs["school"], admission_number="A002", first_name="Other")
    other_enrollment = enrollment_factory(
        student=other, class_arm=fs["class_arm"], academic_year=fs["academic_year"]
    )
    assessment = assessment_factory(class_subject=fs["class_subject"], term=fs["term"], score_category="ca")
    assignment = assignment_factory(class_subject=fs["class_subject"], term=fs["term"])
    question = question_factory(assessment=assessment)
    question_option_factory(question=question, is_correct=True)

    def records(student, enrollment, number):
        return {
            "students": student,
            "enrollments": enrollment,
            "attendance": attendance_factory(enrollment=enrollment),
            "results": result_factory(assessment=assessment, student=student, status="published"),
            "invoices": invoice_factory(
                student=student, term=fs["term"], invoice_number=number, status="issued"
            ),
            "assignment-submissions": assignment_submission_factory(assignment=assignment, student=student),
        }

    def user(email):
        return user_factory(organization=organization, email=email, password="s3cret-pass!")

    student_user = user("student@example.com")
    own.user = student_user
    own.save(update_fields=["user"])
    parent_user = user("parent@example.com")
    guardian_student_factory(student=own, guardian=guardian_factory(organization=organization, user=parent_user))
    staff_user = user("office@example.com")
    for account in (student_user, parent_user, staff_user):
        _grant_everything(account)

    for audience in ("all", "staff"):
        announcement_factory(school=fs["school"], title=audience, audience=audience, published_at="2025-09-01T08:00Z")
    announcement_factory(school=fs["school"], title="draft")

    return {
        "own": records(own, fs["enrollment"], "INV-1"),
        "other": records(other, other_enrollment, "INV-2"),
        "student": student_user, "parent": parent_user, "staff": staff_user,
        "assignment": assignment, "question": question, "assessment": assessment, "fs": fs,
    }


RESOURCES = ["students", "enrollments", "attendance", "results", "invoices", "assignment-submissions"]


@pytest.mark.django_db
@pytest.mark.parametrize("who", ["student", "parent"])
def test_family_accounts_see_only_their_own_records(api_client, family, who):
    _login(api_client, family[who])
    for resource in RESOURCES:
        own, other = family["own"][resource], family["other"][resource]
        assert _ids(api_client.get(f"/api/v1/{resource}")) == {str(own.public_id)}, resource
        assert api_client.get(f"/api/v1/{resource}/{own.public_id}").status_code == 200, resource
        assert api_client.get(f"/api/v1/{resource}/{other.public_id}").status_code == 404, resource


@pytest.mark.django_db
def test_asking_for_another_student_by_id_returns_nothing(api_client, family):
    _login(api_client, family["student"])
    other = family["other"]["students"].public_id
    for resource in ["invoices", "results", "assignment-submissions", "enrollments"]:
        assert _ids(api_client.get(f"/api/v1/{resource}?student_id={other}")) == set(), resource


@pytest.mark.django_db
def test_staff_are_not_narrowed(api_client, family):
    _login(api_client, family["staff"])
    for resource in RESOURCES:
        assert len(_ids(api_client.get(f"/api/v1/{resource}"))) == 2, resource


@pytest.mark.django_db
@pytest.mark.parametrize("who", ["student", "parent"])
def test_family_accounts_cannot_reach_management_routes_or_change_records(api_client, family, who):
    _login(api_client, family[who])
    for path in ["staff", "guardians", "ledger-entries", "documents", "student-answers/x/grade"]:
        assert api_client.get(f"/api/v1/{path}").status_code in (403, 404), path
    assert api_client.get("/api/v1/staff").status_code == 403
    own = family["own"]
    assert api_client.patch(f"/api/v1/students/{own['students'].public_id}", {}, format="json").status_code == 403
    assert api_client.delete(f"/api/v1/invoices/{own['invoices'].public_id}").status_code == 403
    assert api_client.post("/api/v1/results", {}, format="json").status_code == 403
    publish = f"/api/v1/results/{own['results'].public_id}/publish"
    assert api_client.post(publish, {}, format="json").status_code == 403


@pytest.mark.django_db
def test_student_cannot_submit_work_as_someone_else(api_client, family):
    _login(api_client, family["student"])
    other = str(family["other"]["students"].public_id)
    assignment = str(family["assignment"].public_id)

    text = api_client.post(
        "/api/v1/assignment-submissions",
        {"assignment": assignment, "student": other, "text_content": "forged"}, format="json",
    )
    upload = api_client.post(
        "/api/v1/assignment-submissions/upload",
        {"assignment": assignment, "student": other}, format="multipart",
    )
    answer = api_client.post(
        "/api/v1/student-answers",
        {"question": str(family["question"].public_id), "student": other, "text_answer": "forged"},
        format="json",
    )
    assert [text.status_code, upload.status_code, answer.status_code] == [403, 403, 403]


@pytest.mark.django_db
def test_parent_cannot_submit_work(api_client, family):
    _login(api_client, family["parent"])
    response = api_client.post(
        "/api/v1/assignment-submissions",
        {"assignment": str(family["assignment"].public_id),
         "student": str(family["own"]["students"].public_id), "text_content": "x"},
        format="json",
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_answer_key_draft_notices_and_unpublished_scores_are_hidden(api_client, family):
    result = family["own"]["results"]
    result.status = "verified"
    result.save(update_fields=["status"])
    _login(api_client, family["student"])

    options = api_client.get("/api/v1/question-options").json()["data"]["results"]
    assert options and all("is_correct" not in option for option in options)
    assert _ids(api_client.get("/api/v1/results")) == set()
    titles = {row["title"] for row in api_client.get("/api/v1/announcements").json()["data"]["results"]}
    assert titles == {"all"}


def _routes(patterns):
    for pattern in patterns:
        if hasattr(pattern, "url_patterns"):
            if getattr(pattern, "namespace", None) != "web":
                yield from _routes(pattern.url_patterns)
        else:
            yield pattern


def test_every_per_student_route_open_to_families_is_narrowed():
    """A guard for later changes: listing a route in portal.py is only safe
    if its view actually applies the row scoping."""
    scoped_by_hand = {"report-card-pdf", "assignment-submission-download"}
    views = {p.name: getattr(p.callback, "view_class", None) for p in _routes(get_resolver().url_patterns)}
    for name in portal._OWN_RECORDS:
        routes = [r for r in portal._READ_ROUTES if r.rsplit("-", 1)[0] in (name, f"{name}-list")]
        routes = [r for r in routes if r in views and r not in scoped_by_hand]
        assert routes, name
        for route in routes:
            assert issubclass(views[route], TenantAPIView), route
