"""Database-level ledger guarantees (Postgres only; a no-op elsewhere, like
enable_rls). Ported from Plutus's forbid_update_delete() and
check_ledger_entry_balance() triggers:

1. journal and ledger rows can never be UPDATEd or DELETEd (append-only);
   a correction is a new, reversing journal.
2. a deferred constraint trigger rejects any transaction that commits a
   journal whose debits and credits differ.
3. a ledger line's account must belong to the same organization as the
   line, because RLS only checks the line's own organization_id and a plain
   foreign key would happily point at another tenant's account.
"""
from django.db import migrations

FORWARDS = [
    """
    CREATE OR REPLACE FUNCTION accounting_forbid_update_delete() RETURNS trigger AS $$
    BEGIN
        RAISE EXCEPTION '% is append-only; % is not allowed', TG_TABLE_NAME, TG_OP;
    END;
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE TRIGGER trg_accounting_journal_append_only
    BEFORE UPDATE OR DELETE ON accounting_journal_entry
    FOR EACH ROW EXECUTE FUNCTION accounting_forbid_update_delete()
    """,
    """
    CREATE TRIGGER trg_accounting_ledger_append_only
    BEFORE UPDATE OR DELETE ON accounting_ledger_entry
    FOR EACH ROW EXECUTE FUNCTION accounting_forbid_update_delete()
    """,
    """
    CREATE OR REPLACE FUNCTION accounting_check_journal_balance() RETURNS trigger AS $$
    DECLARE
        diff bigint;
    BEGIN
        SELECT COALESCE(SUM(debit_minor), 0) - COALESCE(SUM(credit_minor), 0)
          INTO diff
          FROM accounting_ledger_entry
         WHERE journal_id = NEW.journal_id;
        IF diff <> 0 THEN
            RAISE EXCEPTION 'journal % is unbalanced: debits minus credits = %', NEW.journal_id, diff;
        END IF;
        RETURN NULL;
    END;
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE CONSTRAINT TRIGGER trg_accounting_journal_balance
    AFTER INSERT ON accounting_ledger_entry
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION accounting_check_journal_balance()
    """,
    """
    CREATE OR REPLACE FUNCTION accounting_check_line_tenancy() RETURNS trigger AS $$
    DECLARE
        account_org bigint;
        journal_org bigint;
    BEGIN
        SELECT organization_id INTO account_org FROM accounting_chart_account WHERE id = NEW.account_id;
        SELECT organization_id INTO journal_org FROM accounting_journal_entry WHERE id = NEW.journal_id;
        IF account_org IS DISTINCT FROM NEW.organization_id
           OR journal_org IS DISTINCT FROM NEW.organization_id THEN
            RAISE EXCEPTION 'ledger line organization does not match its account or journal';
        END IF;
        RETURN NEW;
    END;
    $$ LANGUAGE plpgsql
    """,
    """
    CREATE TRIGGER trg_accounting_ledger_tenancy
    BEFORE INSERT ON accounting_ledger_entry
    FOR EACH ROW EXECUTE FUNCTION accounting_check_line_tenancy()
    """,
]

BACKWARDS = [
    "DROP TRIGGER IF EXISTS trg_accounting_ledger_tenancy ON accounting_ledger_entry",
    "DROP TRIGGER IF EXISTS trg_accounting_journal_balance ON accounting_ledger_entry",
    "DROP TRIGGER IF EXISTS trg_accounting_ledger_append_only ON accounting_ledger_entry",
    "DROP TRIGGER IF EXISTS trg_accounting_journal_append_only ON accounting_journal_entry",
    "DROP FUNCTION IF EXISTS accounting_check_line_tenancy()",
    "DROP FUNCTION IF EXISTS accounting_check_journal_balance()",
    "DROP FUNCTION IF EXISTS accounting_forbid_update_delete()",
]


def _run(statements):
    def apply(apps, schema_editor):
        if schema_editor.connection.vendor != "postgresql":
            return
        with schema_editor.connection.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)

    return apply


class Migration(migrations.Migration):
    dependencies = [("accounting", "0001_initial")]

    operations = [migrations.RunPython(_run(FORWARDS), _run(BACKWARDS))]
