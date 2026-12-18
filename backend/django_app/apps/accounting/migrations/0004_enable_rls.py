from django.db import migrations

from apps.tenancy.db import enable_rls


class Migration(migrations.Migration):
    dependencies = [("accounting", "0003_seed_permissions")]

    operations = [
        enable_rls("accounting_chart_account"),
        enable_rls("accounting_period"),
        enable_rls("accounting_posting_mapping"),
        enable_rls("accounting_journal_entry"),
        enable_rls("accounting_ledger_entry"),
    ]
