"""Record-level access for students and parents ("portal" accounts).

RBAC permissions are organisation-wide: `invoices.view` means every invoice
in the school. That is right for staff and wrong for a family account, so
for portal accounts this module adds two restrictions on top of RBAC:

1. Deny by default. Only the API routes named below are reachable at all.
   A new endpoint is closed to students and parents until listed here.
2. Row scoping. Querysets of per-student records are narrowed to the
   account's own student, or a guardian's linked children.

An account is a portal account when it is linked to a Student or Guardian
record and is neither a superuser nor linked to a Staff record.
"""
from rest_framework.exceptions import PermissionDenied

from .default_roles import FAMILY_ROLES

_READ = frozenset({"GET", "HEAD", "OPTIONS"})

# Reference data a family account may read; none of it is per-student.
_REFERENCE = (
    "school", "campus", "academic-year", "term", "class-level", "class-arm", "subject",
    "class-subject", "room", "period", "timetable-slot", "exam", "exam-schedule",
    "assessment", "question", "question-option", "assignment", "announcement",
    "grading-scheme", "grade-band", "fee-structure", "fee-item", "library-book",
    "library-copy",
)
# Per-student records; every one is narrowed by scope_queryset().
_OWN_RECORDS = (
    "student", "enrollment", "attendance", "result", "student-answer",
    "assignment-submission", "invoice", "invoice-line", "payment", "receipt",
    "library-member", "library-loan", "library-fine", "report-card",
)

_READ_ROUTES = frozenset(
    {f"{name}-{kind}" for name in _REFERENCE + _OWN_RECORDS for kind in ("list-create", "list", "detail")}
    | {"report-card-pdf", "assignment-submission-download"}
)

# Routes that already act only on the caller's own data, or that a family
# account is meant to write to. Writes naming a student are checked in the
# view with require_own_student().
_OPEN_ROUTES = frozenset(
    {
        "auth-login", "auth-refresh", "auth-logout", "auth-me", "auth-mfa-enroll", "auth-mfa-verify",
        "message-list-create", "message-mark-read", "notification-list", "notification-mark-read",
        "notification-mark-all-read", "notification-preferences", "dashboard-summary",
        "dashboard-my-children", "dashboard-my-assignments", "dashboard-my-attendance",
        "dashboard-my-results", "dashboard-my-invoices", "report-card-verify",
        "cbt-my-candidate-list", "cbt-my-attempt-start", "cbt-my-attempt-detail",
        "cbt-my-attempt-heartbeat", "cbt-my-attempt-answer", "cbt-my-attempt-flag",
        "cbt-my-attempt-event", "cbt-my-attempt-submit",
    }
)
_STUDENT_WRITE_ROUTES = frozenset(
    {"student-answer-list-create", "assignment-submission-list-create", "assignment-submission-upload"}
)


def is_portal_user(user) -> bool:
    if not getattr(user, "is_authenticated", False) or user.is_superuser:
        return False
    if getattr(user, "staff_profile", None) is not None:
        return False
    if (
        getattr(user, "student_profile", None) is not None
        or getattr(user, "guardian_profile", None) is not None
    ):
        return True
    # A login holding only family roles but no linked record (unlinked, or
    # set up by hand) must still not see the whole school.
    held = set(user.user_roles.values_list("role__name", flat=True))
    return bool(held) and held <= FAMILY_ROLES


def check_route(user, url_name: str | None, method: str) -> None:
    if not is_portal_user(user) or url_name in _OPEN_ROUTES:
        return
    if method in _READ and url_name in _READ_ROUTES:
        return
    if (
        method == "POST"
        and url_name in _STUDENT_WRITE_ROUTES
        and getattr(user, "student_profile", None) is not None
    ):
        return
    raise PermissionDenied("This account can only access its own records.")


def own_student_ids(user) -> list[int]:
    student = getattr(user, "student_profile", None)
    if student is not None:
        return [student.pk]
    guardian = getattr(user, "guardian_profile", None)
    if guardian is None:
        return []
    from apps.parents.models import GuardianStudent

    return list(
        GuardianStudent.objects.filter(
            guardian=guardian, deleted_at__isnull=True
        ).values_list("student_id", flat=True)
    )


def require_own_student(user, student) -> None:
    if is_portal_user(user) and student.pk not in own_student_ids(user):
        raise PermissionDenied("You can only submit work for yourself.")


# model label -> (lookup from the model to the student pk, extra conditions)
_SCOPES = {
    "students.Student": ("pk", {}),
    "academics.Enrollment": ("student_id", {}),
    "attendance.Attendance": ("enrollment__student_id", {}),
    # Scores and report cards stay hidden until the school publishes them.
    "examinations.Result": ("student_id", {"status": "published"}),
    "examinations.StudentAnswer": ("student_id", {}),
    "assignments.AssignmentSubmission": ("student_id", {}),
    "report_cards.ReportCard": ("student_id", {"status": "published"}),
    "finance.Invoice": ("student_id", {}),
    "finance.InvoiceLine": ("invoice__student_id", {}),
    "finance.Payment": ("invoice__student_id", {}),
    "finance.Receipt": ("payment__invoice__student_id", {}),
    "library.LibraryMember": ("student_id", {}),
    "library.LibraryLoan": ("member__student_id", {}),
    "library.LibraryFine": ("loan__member__student_id", {}),
}


def scope_queryset(user, queryset):
    """Narrows `queryset` for a portal account; a no-op for everyone else."""
    if not is_portal_user(user):
        return queryset
    label = queryset.model._meta.label
    if label == "communication.Announcement":
        audience = "students" if getattr(user, "student_profile", None) is not None else "parents"
        return queryset.filter(published_at__isnull=False, audience__in=["all", audience])
    scope = _SCOPES.get(label)
    if scope is None:
        return queryset
    lookup, extra = scope
    return queryset.filter(**{f"{lookup}__in": own_student_ids(user)}, **extra)
