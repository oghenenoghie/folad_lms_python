"""The four roles every installation starts with, and the rules for handing
them out when a login is linked to a school record.

A default role is only given to a login that has no role of its own, so
roles an administrator chose are never added to or replaced.
"""
from .models import Role, UserRole

STUDENT, PARENT, TEACHER, STAFF = "STUDENT", "PARENT", "TEACHER", "STAFF"
FAMILY_ROLES = frozenset({STUDENT, PARENT})

_SCHOOL_REFERENCE = (
    "schools campuses academic_years terms class_levels class_arms subjects class_subjects "
    "periods rooms timetable_slots announcements"
).split()


def _codes(modules, *actions):
    return {f"{module}.{action}" for module in modules for action in actions}


# Family accounts are additionally limited to their own records by
# apps.accounts.portal; these grants only say which kinds of record.
_FAMILY = _codes(
    _SCHOOL_REFERENCE
    + (
        "students enrollments attendance exams exam_schedules assessments questions question_options "
        "student_answers results grading_schemes grade_bands assignments assignment_submissions "
        "fee_structures fee_items invoices invoice_lines payments receipts report_cards "
        "library_books library_copies library_members library_loans library_fines"
    ).split(),
    "view",
)

ROLES = {
    STUDENT: ("Student", _FAMILY | {"assignment_submissions.create", "student_answers.create"}),
    PARENT: ("Parent", _FAMILY),
    STAFF: ("Staff", _codes(_SCHOOL_REFERENCE, "view")),
    TEACHER: (
        "Teacher",
        _codes(_SCHOOL_REFERENCE, "view")
        | _codes(
            ("students guardians guardian_students staff teachers enrollments exams exam_schedules "
             "grading_schemes grade_bands report_cards psychomotor_traits").split(),
            "view",
        )
        | _codes(("attendance", "assessments", "assignments", "questions", "question_options"),
                 "view", "create", "update")
        | _codes(("cbt_topics", "cbt_questions", "cbt_exams"), "view", "create", "update")
        | _codes(("results",), "view", "create", "update", "submit", "finalize")
        | {"assignment_submissions.view", "assignment_submissions.update", "student_answers.view",
           "student_answers.grade", "report_cards.update", "psychomotor_traits.update",
           "cbt_questions.submit", "cbt_exam_candidates.view", "cbt_exam_candidates.manage",
           "cbt_attempts.view", "cbt_attempts.grade", "cbt_media.view", "cbt_media.upload"},
    ),
}


def assign_default_role(user, name: str) -> None:
    """Gives `user` the named role if they hold none (a teacher profile may
    also upgrade a login that so far only has the plain Staff role)."""
    if user is None or user.is_superuser:
        return
    held = set(UserRole.objects.filter(user=user).values_list("role__name", flat=True))
    replaceable = {STAFF} if name == TEACHER else set()
    if held - replaceable:
        return
    role = Role.objects.filter(name=name).first()
    if role is not None:
        UserRole.objects.get_or_create(user=user, role=role)


def remove_default_roles(user_id: int, names) -> None:
    for user_role in UserRole.objects.filter(user_id=user_id, role__name__in=names):
        user_role.delete()  # one at a time so the permission cache is cleared
