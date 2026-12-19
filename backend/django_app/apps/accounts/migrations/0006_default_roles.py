from django.db import migrations

from apps.accounts.default_roles import ROLES


def seed(apps, schema_editor):
    Permission = apps.get_model("accounts", "Permission")
    Role = apps.get_model("accounts", "Role")
    RolePermission = apps.get_model("accounts", "RolePermission")
    for name, (label, codes) in ROLES.items():
        # A role that already exists under this name keeps its own grants.
        role, created = Role.objects.get_or_create(name=name, defaults={"label": label})
        if created:
            RolePermission.objects.bulk_create(
                [RolePermission(role=role, permission=p) for p in Permission.objects.filter(code__in=codes)]
            )
    backfill(apps, schema_editor)


def backfill(apps, schema_editor):
    """Gives existing linked logins without any role their default one."""
    Role = apps.get_model("accounts", "Role")
    UserRole = apps.get_model("accounts", "UserRole")
    Organization = apps.get_model("tenancy", "Organization")
    profiles = (
        ("students", "Student", "STUDENT", {}),
        ("parents", "Guardian", "PARENT", {}),
        ("staff", "Staff", "TEACHER", {"teacher_profile__isnull": False}),
        ("staff", "Staff", "STAFF", {}),
    )
    for organization_id in Organization.objects.values_list("pk", flat=True):
        # These tables have row-level security: without this the queries
        # below would silently see nothing.
        if schema_editor.connection.vendor == "postgresql":
            with schema_editor.connection.cursor() as cursor:
                cursor.execute("SELECT set_config('app.current_org', %s, false)", [str(organization_id)])
        for app_label, model, role_name, extra in profiles:
            rows = apps.get_model(app_label, model)._base_manager.filter(
                organization_id=organization_id, user__isnull=False, user__is_superuser=False, **extra
            )
            role = Role.objects.get(name=role_name)
            for user_id in list(rows.values_list("user_id", flat=True)):
                if not UserRole.objects.filter(user_id=user_id).exists():
                    UserRole.objects.create(user_id=user_id, role=role)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0005_role_public_id"),
        ("tenancy", "__first__"),
        ("academics", "0002_seed_permissions"),
        ("assignments", "0002_seed_permissions"),
        ("attendance", "0002_seed_permissions"),
        ("cbt", "0020_seed_import_permissions"),
        ("communication", "0002_seed_permissions"),
        ("documents", "0002_seed_permissions"),
        ("examinations", "0007_seed_question_bank_permissions"),
        ("finance", "0002_seed_permissions"),
        ("hostel", "0002_seed_permissions"),
        ("inventory", "0002_seed_permissions"),
        ("library", "0002_seed_permissions"),
        ("parents", "0003_seed_permissions"),
        ("report_cards", "0016_seed_psychomotor_permissions"),
        ("reports", "0002_seed_permissions"),
        ("schools", "0002_seed_permissions"),
        ("staff", "0002_seed_permissions"),
        ("students", "0002_seed_permissions"),
        ("timetable", "0002_seed_permissions"),
        ("transport", "0002_seed_permissions"),
    ]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
