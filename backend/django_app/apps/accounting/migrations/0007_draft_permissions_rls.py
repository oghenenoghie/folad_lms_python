from django.db import migrations

from apps.tenancy.db import enable_rls

CODES = [
    ("journals.draft", "journals", "draft", "Submit manual journals for approval"),
    ("journals.approve", "journals", "approve", "Approve or reject drafted manual journals"),
]


def forwards(apps, schema_editor):
    Permission = apps.get_model("accounts", "Permission")
    for code, module, action, description in CODES:
        Permission.objects.get_or_create(
            code=code, defaults={"module": module, "action": action, "description": description}
        )


def backwards(apps, schema_editor):
    Permission = apps.get_model("accounts", "Permission")
    Permission.objects.filter(code__in=[code for code, *_ in CODES]).delete()


class Migration(migrations.Migration):
    dependencies = [("accounting", "0006_journal_draft")]

    operations = [
        migrations.RunPython(forwards, backwards),
        enable_rls("accounting_journal_draft"),
    ]
