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
| Finance invoice (incl. line discounts), payment, refund posting | Wired and tested (see below). Student credits, bad-debt write-off, gateway settlement: builders exist, **not wired** |
| Income statement, balance sheet | Built, tested (balance equation checked at several dates, per-school filter) |
| Maker-checker for manual journals | Built, tested; self-approval refused in the service and by a DB CHECK |
| Year-end close | Built, tested (once per fiscal year, per-school dimensions kept) |
| Default chart of accounts | **Unreviewed by an accountant** (API flags `pending_accountant_review`) |
| VAT / WHT accounts | **Not seeded**: tax treatment of school fees is unverified |
| Bank reconciliation, fixed assets, payroll import | **Not built** |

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
| GET | `accounting/reports/income-statement?date_from&date_to&school_id` (both dates required) | `accounting_reports.view` |
| GET | `accounting/reports/balance-sheet?as_of&school_id` (`as_of` required) | `accounting_reports.view` |
| GET/POST | `accounting/journal-drafts` | `journals.view` / `journals.draft` |
| GET | `accounting/journal-drafts/<id>` | `journals.view` |
| POST | `accounting/journal-drafts/<id>/approve`, `/reject` (reject needs `reason`) | `journals.approve` |
| POST | `accounting/periods/close-year` (`fiscal_year`) | `accounting_periods.manage` |

Errors: rule violation 400; closed period or duplicate posting 409; unknown id 404.

### Statements, approvals and year-end

- **Sign convention.** The trial balance returns raw `debit - credit`. The income statement and balance sheet return each section in its natural sign (revenue, liabilities and equity positive when credit-balanced), so the numbers can be shown as they are.
- **Balance sheet before a close.** Revenue and expense accounts are not zero until a year-end close, so their running net is shown as `current_earnings_minor` inside equity. `is_balanced` therefore holds at every date, closed or not.
- **Income statement and closing entries.** Journals of source `year_end_close` are excluded, so a closed year still reports what it earned.
- **Maker-checker.** Manual journals can go in as a draft (`journals.draft`); only a *different* user holding `journals.approve` can approve it, which posts the real journal (authored as the maker, `source_event` `journal_draft.approved`). The period, accounts and dimensions are re-checked at approval. `journals.post` still posts directly, so **grant `journals.post` only to people allowed to bypass approval**. Rejecting needs `journals.approve` and a reason.
- **Year-end close.** `close-year` needs the fiscal year's periods to exist and its **last period to still be open**, dates the journal on that period's last day, zeroes every revenue and expense account (per school and department) into the `RETAINED_EARNINGS` role account, and can run once per year. Close the periods afterwards. To redo a close, reverse the closing journal and correct by hand.

## Finance posts through this ledger

Since the cutover, `apps/finance` writes no ledger rows of its own. Its single
helper `finance/services/ledger_service.py` posts one journal per event:

| Event | Journal (source_type / source_event) |
|---|---|
| Invoice issued | Dr fees receivable (net) / Cr tuition revenue (gross); with line discounts also Dr discounts and scholarships (`fee_invoice` / `invoice.issued`) |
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
- All revenue goes to the tuition account. Splitting by fee category and student credits (overpayment is rejected by finance today) are not wired. Discounts are posted as contra-revenue from the discount already applied to each invoice line; a scholarship reaches the ledger only through the discount it applies to an invoice line.
- Payments post on `paid_at`, refunds on `processed_at`, issue and cancel on today's date.


## Permissions

Seeded in accounting migrations `0003` and `0007` (`journals.draft`, `journals.approve`); no role is granted them by default. Finance
users who need the trial balance or journals need `accounting_reports.view` and
`journals.view` assigned explicitly.

## Frontend (`frontend/src/app/(app)/accounting`)

Separate Next.js app, talking to this API only through the server-side BFF. Screens: journals (list, detail, reverse, new manual journal with a live balance check), approvals (approve / reject drafts), chart of accounts, reports (trial balance, income statement, balance sheet) and periods (generate, close, reopen, year-end close).

- Amounts are held as integer minor units and parsed from the typed decimal string, never through floats.
- The screens do not know the user's permissions: a user without a permission sees "You don't have access" (API 403), and the API stays the only enforcement point.
- Not built: fee invoice and payment screens, account create/edit, posting-role mapping screen, account ledger drill-down, school/department filters and dimensions on journal lines, export/print.
- Checked locally in a browser against a seeded backend: manual journal post and reversal, draft approval by a second user (and refusal for a user without the permission), the three statements balancing, axe (WCAG 2.2 AA) with 0 violations, Lighthouse accessibility 100. Not checked: period close/reopen and year-end close through the UI.
