# Finance and inventory screens (Next.js frontend)

Built on the existing APIs. No backend change.

## Screens
- `/finance/invoices`: list with status filter and student names; new invoice; detail page with lines (draft only), issue, cancel, payments, refunds, receipt status.
- `/finance/payments`, `/finance/refunds`: read-only lists linked to their invoice.
- `/finance/fees`: fee structures and their items (create, edit, delete).
- `/finance/discounts`: discounts and scholarships (create, edit, delete).
- `/finance/ledger`: read-only fee sub-ledger.
- `/inventory/items`, `/suppliers`, `/orders`, `/movements`: CRUD, low-stock flag, purchase order mark-ordered / receive / cancel, stock movements.

## How writes work
`lib/resources/specs.ts` is the single allow-list of writable resources and fields. `lib/actions/resources.ts` re-validates every value on the server from those specs (UUIDs, dates, money as integer minor units, enums) before calling Django through the BFF. The browser never talks to Django. Permissions are enforced only by the API; pages show a no-access state on 403.

## Known gaps
- Purchases do not post to the accounting ledger; no supplier bills or payables.
- One item per purchase order. No stock valuation.
- No printable or PDF invoice; no non-student invoices.
- Receipt links work only once the backend has generated the file.
- Student names come from the students list endpoint (first 200).

## Invoice QR verification
- Every issued invoice carries a signed token `<public_id>.<signature>` (HMAC-SHA256 over id, number, total, currency and issue time, keyed by `INVOICE_VERIFY_KEY`, default `SECRET_KEY`). Drafts have none. Nothing is stored.
- The invoice page shows a QR code linking to `/verify/invoice/<token>` (public, no login). The page calls `GET /api/v1/invoices/verify/<token>` (throttled 30/min).
- Results: genuine (shows number, school, amount, dates, live status, student initials only), altered (409: number or amount changed after issue), unknown (404).
- Set `INVOICE_VERIFY_KEY` explicitly in production and do not rotate it: rotation invalidates every printed QR. Set `APP_PUBLIC_URL` on Vercel if the QR must not rely on request headers.
- Limits: the QR proves the invoice's number and amount match the system record, not who is holding it; status is live, not signed. "Print invoice" is the browser print of the page with the sidebar hidden; there is no PDF generator yet.
