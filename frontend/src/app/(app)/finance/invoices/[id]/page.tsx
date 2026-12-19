import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { headers } from "next/headers";
import { InvoiceQr } from "@/components/finance/invoice-qr";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ActionButton } from "@/components/cbt/action-button";
import { DeleteButton, ResourceDialog } from "@/components/resources/resource-dialog";
import { NoAccess } from "@/components/empty-state";
import { formatDate, formatMoney } from "@/lib/accounting/format";
import { getList, getLookups, getOne, studentName } from "@/lib/ops/server";
import { runAction } from "@/lib/actions/resources";
import { INVOICE_STATUS, METHOD, STATUS_WORD } from "@/lib/ops/labels";
import type { Discount, FeeItem, Invoice, InvoiceLine, Payment, Receipt, Refund } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Invoice" };
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export default async function InvoicePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const inv = await getOne<Invoice>(`/api/v1/invoices/${id}`);
  if (!inv) return <NoAccess what="this invoice" />;

  const [lines, payments, refunds, receipts, feeItems, discounts, lk] = await Promise.all([
    getList<InvoiceLine>("/api/v1/invoice-lines", { invoice_id: id }),
    getList<Payment>("/api/v1/payments", { invoice_id: id }),
    getList<Refund>("/api/v1/refunds"),
    getList<Receipt>("/api/v1/receipts"),
    getList<FeeItem>("/api/v1/fee-items"),
    getList<Discount>("/api/v1/discounts"),
    getLookups(),
  ]);
  const cur = inv.currency_code;
  const draft = inv.status === "draft";
  const canPay = inv.status === "issued" || inv.status === "partially_paid";
  const paymentIds = new Set((payments ?? []).map((p) => p.public_id));
  const myRefunds = (refunds ?? []).filter((r) => paymentIds.has(r.payment));
  const receiptFor = new Map((receipts ?? []).map((r) => [r.payment, r]));
  const paid = (payments ?? []).filter((p) => p.status === "successful").reduce((s, p) => s + p.amount_minor, 0);
  const refunded = myRefunds.filter((r) => r.status === "completed").reduce((s, r) => s + r.amount_minor, 0);
  const feeLabel = new Map((feeItems ?? []).map((f) => [f.public_id, f.name]));
  const feeRefs = (feeItems ?? []).map((f) => ({ value: f.public_id, label: `${f.name} (${formatMoney(f.amount_minor, f.currency_code)})` }));
  const discountRefs = (discounts ?? []).filter((d) => d.is_active).map((d) => ({ value: d.public_id, label: d.name }));
  const discountName = new Map((discounts ?? []).map((d) => [d.public_id, d.name]));
  const term = lk.terms.get(inv.term);
  let verifyUrl: string | null = null;
  if (inv.verification_token) {
    const h = await headers();
    const host = h.get("x-forwarded-host") ?? h.get("host");
    const proto = h.get("x-forwarded-proto") ?? (host?.startsWith("localhost") ? "http" : "https");
    const base = process.env.APP_PUBLIC_URL?.replace(/\/$/, "") ?? `${proto}://${host}`;
    verifyUrl = `${base}/verify/invoice/${inv.verification_token}`;
  }

  return (
    <div className="space-y-8">
      <Link href="/finance/invoices" className="text-sm text-muted-foreground hover:underline">
        ← All invoices
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h2 className="text-lg font-medium">
            Invoice {inv.invoice_number} <Badge variant={inv.status === "paid" ? "default" : "outline"}>{INVOICE_STATUS[inv.status]}</Badge>
          </h2>
          <p className="text-sm text-muted-foreground">
            {studentName(lk.students.get(inv.student))} · {term ? lk.termLabel(term) : ""}
            {inv.due_date ? ` · due ${formatDate(inv.due_date)}` : ""}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {draft && (
            <>
              <ActionButton
                variant="default"
                success="Invoice issued and posted to the ledger"
                action={async () => {
                  "use server";
                  return runAction("invoice_issue", id);
                }}
              >
                Issue invoice
              </ActionButton>
              <ResourceDialog resource="invoice" id={id} title="Edit invoice" initial={{ due_date: inv.due_date ?? "" }} trigger="Edit due date" />
              <DeleteButton resource="invoice" id={id} label={`invoice ${inv.invoice_number}`} />
            </>
          )}
          {(inv.status === "issued" || inv.status === "partially_paid") && (
            <ActionButton
              variant="outline"
              success="Invoice cancelled"
              action={async () => {
                "use server";
                return runAction("invoice_cancel", id);
              }}
            >
              Cancel invoice
            </ActionButton>
          )}
        </div>
      </div>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-medium">Lines</h3>
          {draft && (
            <ResourceDialog
              resource="invoice_line"
              title="Add a line"
              refs={{ fee_item: feeRefs, discount: discountRefs }}
              presets={{ invoice: id }}
              initial={{ quantity: "1" }}
              trigger="Add line"
            />
          )}
        </div>
        {lines === null ? (
          <NoAccess what="invoice lines" />
        ) : lines.length === 0 ? (
          <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">No lines yet. Add a fee item before issuing.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Description</TableHead>
                <TableHead className="text-right">Qty</TableHead>
                <TableHead className="text-right">Unit</TableHead>
                <TableHead className="text-right">Discount</TableHead>
                <TableHead className="text-right">Amount</TableHead>
                {draft && <TableHead className="w-20" />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {lines.map((l) => (
                <TableRow key={l.public_id}>
                  <TableCell>
                    {l.description || (l.fee_item ? feeLabel.get(l.fee_item) : "Line")}
                    {l.discount && <span className="ml-2 text-xs text-muted-foreground">{discountName.get(l.discount)}</span>}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{l.quantity}</TableCell>
                  <TableCell className="text-right tabular-nums">{formatMoney(l.unit_amount_minor, cur)}</TableCell>
                  <TableCell className="text-right tabular-nums">{l.discount_amount_minor ? formatMoney(-l.discount_amount_minor, cur) : ""}</TableCell>
                  <TableCell className="text-right tabular-nums">{formatMoney(l.amount_minor, cur)}</TableCell>
                  {draft && (
                    <TableCell className="text-right">
                      <DeleteButton resource="invoice_line" id={l.public_id} label="this line" />
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
            <TableFooter>
              <TableRow>
                <TableCell colSpan={4} className="font-medium">
                  Total
                </TableCell>
                <TableCell className="text-right font-medium tabular-nums">{formatMoney(inv.total_minor, cur)}</TableCell>
                {draft && <TableCell />}
              </TableRow>
            </TableFooter>
          </Table>
        )}
      </section>

      {verifyUrl && <InvoiceQr url={verifyUrl} invoiceNumber={inv.invoice_number} />}

      {!draft && (
        <section className="space-y-3 print:hidden">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-medium">Payments</h3>
            {canPay && (
              <ResourceDialog
                resource="payment"
                title="Record a payment"
                description="Records money received against this invoice."
                presets={{ invoice: id }}
                initial={{ method: "bank_transfer" }}
                variant="default"
                submitLabel="Record payment"
                trigger="Record payment"
              />
            )}
          </div>
          <p className="text-sm text-muted-foreground">
            Paid {formatMoney(paid, cur)}
            {refunded ? `, refunded ${formatMoney(refunded, cur)}` : ""}. Balance {formatMoney(inv.total_minor - paid + refunded, cur)}.
          </p>
          {payments === null ? (
            <NoAccess what="payments" />
          ) : payments.length === 0 ? (
            <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">No payments recorded.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Reference</TableHead>
                  <TableHead>Method</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Receipt</TableHead>
                  <TableHead className="text-right">Amount</TableHead>
                  <TableHead className="w-24" />
                </TableRow>
              </TableHeader>
              <TableBody>
                {payments.map((p) => {
                  const rc = receiptFor.get(p.public_id);
                  return (
                    <TableRow key={p.public_id}>
                      <TableCell>
                        {p.reference} <Badge variant="outline">{STATUS_WORD[p.status]}</Badge>
                      </TableCell>
                      <TableCell>{METHOD[p.method] ?? p.method}</TableCell>
                      <TableCell className="whitespace-nowrap">{formatDate(p.paid_at.slice(0, 10))}</TableCell>
                      <TableCell>
                        {rc ? (
                          rc.status === "ready" && rc.file_url ? (
                            <a href={rc.file_url} className="underline-offset-4 hover:underline">
                              {rc.receipt_number}
                            </a>
                          ) : (
                            `${rc.receipt_number || "Receipt"} · ${STATUS_WORD[rc.status]}`
                          )
                        ) : (
                          "—"
                        )}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">{formatMoney(p.amount_minor, p.currency_code)}</TableCell>
                      <TableCell className="text-right">
                        {p.status === "successful" && (
                          <ResourceDialog
                            resource="refund"
                            title={`Refund payment ${p.reference}`}
                            presets={{ payment: p.public_id }}
                            submitLabel="Issue refund"
                            trigger="Refund"
                          />
                        )}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          )}
          {myRefunds.length > 0 && (
            <ul className="space-y-1 text-sm text-muted-foreground">
              {myRefunds.map((r) => (
                <li key={r.public_id}>
                  Refund {formatMoney(r.amount_minor, r.currency_code)} · {STATUS_WORD[r.status]} · {r.reason}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
