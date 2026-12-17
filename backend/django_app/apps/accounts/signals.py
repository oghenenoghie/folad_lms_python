from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver

from .cache_keys import invalidate_user_permissions
from .default_roles import PARENT, STAFF, STUDENT, TEACHER, assign_default_role, remove_default_roles
from .models import RolePermission, UserRole


@receiver([post_save, post_delete], sender=UserRole)
def _invalidate_on_user_role_change(sender, instance: UserRole, **kwargs):
    invalidate_user_permissions(instance.user_id, instance.user.organization_id)


@receiver([post_save, post_delete], sender=RolePermission)
def _invalidate_on_role_permission_change(sender, instance: RolePermission, **kwargs):
    affected = UserRole.objects.filter(role_id=instance.role_id).select_related("user")
    for user_role in affected:
        invalidate_user_permissions(user_role.user_id, user_role.user.organization_id)


_PROFILES = ("students.Student", "parents.Guardian", "staff.Staff")


def _default_role_for(instance) -> str:
    label = instance._meta.label
    if label == "students.Student":
        return STUDENT
    if label == "parents.Guardian":
        return PARENT
    return TEACHER if getattr(instance, "teacher_profile", None) is not None else STAFF


def _remember_linked_user(sender, instance, **kwargs):
    instance._previous_user_id = (
        sender._base_manager.filter(pk=instance.pk).values_list("user_id", flat=True).first()
        if instance.pk
        else None
    )


def _apply_default_role(sender, instance, raw=False, **kwargs):
    previous = getattr(instance, "_previous_user_id", None)
    if raw or previous == instance.user_id:
        return
    if previous:
        role = _default_role_for(instance)
        remove_default_roles(previous, [TEACHER, STAFF] if role in (TEACHER, STAFF) else [role])
    if instance.user_id:
        assign_default_role(instance.user, _default_role_for(instance))


for _profile in _PROFILES:
    pre_save.connect(_remember_linked_user, sender=_profile)
    post_save.connect(_apply_default_role, sender=_profile)


@receiver(post_save, sender="staff.Teacher")
def _upgrade_new_teacher(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        assign_default_role(instance.staff.user, TEACHER)
