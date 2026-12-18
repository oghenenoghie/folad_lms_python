# Accounting module (`apps/accounting`)

Double-entry ledger for the school platform, ported from the Plutus accounting
core and adapted to Folad's tenancy model. It is the foundation for M8
(fees, invoices, payments): M8 posts *through* this app and never writes
ledger rows itself.

## Status (read this before relying on anything)

| Area | State |
|---|---|
| Chart of accounts, role mappings, periods, posting, reversal, trial balance, account ledger | Built, covered by tests (Postgres) |
| DB guarantees: append-only, balanced journals, same-tenant lines, RLS | Built; each trigger mutation-tested (removing it fails a test) |
| REST API (`/api/v1/accounting/...`) | Built, RBAC + tenant isolation tested |
| Finance invoice, payment, refund posting | Wired and tested (see below). Discounts, scholarships, credits, gateway settlement, bad debt: builders exist, **not wired** |
| Default chart of accounts | **Unreviewed by an accountant** (API flags `pending_accountant_review`) |
| VAT / WHT accounts | **Not seeded**: tax treatment of school fees is unverified |
| Maker-checker manual journals, balance sheet, income statement, year-end close, bank reconciliation | **Not built** |

## Design

- **Append-only.** `JournalEntry` and `LedgerEntry` cannot be updated or
  deleted (DB trigger). Corrections are a mirrored reversal journal with a
  mandatory reason; a journal can be reversed once.
- **Balanced.** Checked in Python (`assert_balanced`) and again by a deferred
  constraint trigger, so a bypass of the service layer still cannot commit an
  unbalanced journal.
- **Money** is bigint minor units. No floats.
- **Idempotent posting.** Unique on `(organization, source_type, source_id,
  source_event)` where `source_id` is set; a retry raises `DuplicatePostingError`
  carrying the existing journal.
- **Tenancy.** Same three layers as the rest of Folad (`TenantManager`,
  `app.current_org` GUC, RLS). Services additionally require the active tenant
  context to equal the organization passed in. A trigger rejects a ledger
  line whose account belongs to another organization.
- **Ledger lines reference accounts by real FK** (Plutus stored a string code).
  `school` and `department` are reporting dimensions on lines.
- **Posting roles.** Business code posts to roles (`FEES_RECEIVABLE`,
  `TUITION_REVENUE`, ...), resolved to accounts via per-organization mappings
  with type guards, so the chart can be renamed without touching callers.
- **Periods.** Close / reopen (reason of at least 5 characters). Deliberate
  difference from Plutus: once any period exists, a date outside all periods
  is refused rather than allowed.
- Manual journals via the API accept only `manual` and `opening_balance`
  source types. System sources come from services only.

## API

| Method | Path | Permission |
|---|---|---|
| GET/POST | `accounting/accounts` | `chart_accounts.view` / `.manage` |
| GET/PATCH | `accounting/accounts/<id>` (no DELETE) | view / manage |
| POST | `accounting/accounts/seed` (`include_optional`) | `chart_accounts.manage` |
| GET | `accounting/accounts/template` | `chart_accounts.view` |
| GET | `accounting/accounts/<id>/ledger?date_from&date_to` | `accounting_reports.view` |
| GET/PUT | `accounting/posting-mappings` | view / `accounting_mappings.manage` |
| GET | `accounting/periods` | `accounting_periods.view` |
| POST | `accounting/periods/generate`, `<id>/close`, `<id>/reopen` | `accounting_periods.manage` |
| GET/POST | `accounting/journals` | `journals.view` / `journals.post` |
| GET | `accounting/journals/<id>` | `journals.view` |
| POST | `accounting/journals/<id>/reverse` | `journals.reverse` |
| GET | `accounting/reports/trial-balance?as_of&school_id` | `accounting_reports.view` |

Errors: rule violation 400; closed period or duplicate posting 409; unknown id 404.

## Finance posts through this ledger

Since the cutover, `apps/finance` writes no ledger rows of its own. Its single
helper `finance/services/ledger_service.py` posts one journal per event:

| Event | Journal (source_type / source_event) |
|---|---|
| Invoice issued | Dr fees receivable / Cr tuition revenue (`fee_invoice` / `invoice.issued`) |
| Invoice cancelled | `reverse_journal` of the issue journal |
| Payment | Dr cash on hand (method `cash`) or main bank (any other method) / Cr fees receivable (`fee_payment` / `payment.recorded`) |
| Refund | Dr fees receivable / Cr cash or bank (`fee_refund` / `refund.completed`) |

`source_id` is the invoice, payment or refund `public_id`, so a retry cannot
double-post. The school goes on every line as a dimension. A school's chart is
seeded automatically on its first finance posting. Accounting errors (closed
period, unmapped role) surface as `LedgerPostingError`, a `FinanceError`, so
finance endpoints return 409 and the whole transaction rolls back.

Known limits of the cutover:
- `finance_ledger_entry` and `/ledger-entries` are kept as read-only history; nothing writes to them.
- Nothing was backfilled. An invoice issued before the cutover has no journal here, so cancelling it posts nothing, and payments or refunds against it post only their own side (fees receivable can show a credit balance until those invoices are settled). Backfill needs an accountant to confirm opening balances.
- All revenue goes to the tuition account. Splitting by fee category, discounts and scholarships, and student credits (overpayment is rejected by finance today) are not wired.
- Payments post on `paid_at`, refunds on `processed_at`, issue and cancel on today's date.


## Permissions

Seeded in accounting migration `0003`; no role is granted them by default. Finance
users who need the trial balance or journals need `accounting_reports.view` and
`journals.view` assigned explicitly.
