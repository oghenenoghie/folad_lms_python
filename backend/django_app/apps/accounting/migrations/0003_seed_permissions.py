from django.db import migrations

CODES = [
    ("chart_accounts.view", "chart_accounts", "view", "View the chart of accounts"),
    ("chart_accounts.manage", "chart_accounts", "manage", "Create and edit chart accounts, seed the default chart"),
    ("accounting_mappings.manage", "accounting_mappings", "manage", "Change posting role to account mappings"),
    ("accounting_periods.view", "accounting_periods", "view", "View accounting periods"),
    ("accounting_periods.manage", "accounting_periods", "manage", "Generate, close and reopen accounting periods"),
    ("journals.view", "journals", "view", "View journal entries"),
    ("journals.post", "journals", "post", "Post manual journal entries"),
    ("journals.reverse", "journals", "reverse", "Reverse journal entries"),
    ("accounting_reports.view", "accounting_reports", "view", "View trial balance and account ledgers"),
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
    dependencies = [
        ("accounting", "0002_ledger_integrity"),
        ("accounts", "0001_initial"),
    ]

    operations = [migrations.RunPython(forwards, backwards)]
