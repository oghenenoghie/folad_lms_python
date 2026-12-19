import type { Metadata } from "next";
import Link from "next/link";
import { Banknote } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, NoAccess } from "@/components/empty-state";
import { formatDate, formatMoney } from "@/lib/accounting/format";
import { byId, getList } from "@/lib/ops/server";
import { METHOD, STATUS_WORD } from "@/lib/ops/labels";
import type { Invoice, Payment, Receipt } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Payments" };

export default async function PaymentsPage() {
  const [payments, invoices, receipts] = await Promise.all([
    getList<Payment>("/api/v1/payments"),
    getList<Invoice>("/api/v1/invoices"),
    getList<Receipt>("/api/v1/receipts"),
  ]);
  const inv = byId(invoices);
  const rc = new Map((receipts ?? []).map((r) => [r.payment, r]));
  if (payments === null) return <NoAccess what="payments" />;
  if (payments.length === 0) return <EmptyState icon={Banknote} title="No payments" body="Record a payment from an issued invoice." />;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Reference</TableHead>
          <TableHead>Invoice</TableHead>
          <TableHead>Method</TableHead>
          <TableHead>Date</TableHead>
          <TableHead>Receipt</TableHead>
          <TableHead>Status</TableHead>
          <TableHead className="text-right">Amount</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {payments.map((p) => {
          const i = inv.get(p.invoice);
          const r = rc.get(p.public_id);
          return (
            <TableRow key={p.public_id}>
              <TableCell className="font-medium">{p.reference}</TableCell>
              <TableCell>
                <Link href={`/finance/invoices/${p.invoice}`} className="underline-offset-4 hover:underline">
                  {i?.invoice_number ?? "Invoice"}
                </Link>
              </TableCell>
              <TableCell>{METHOD[p.method] ?? p.method}</TableCell>
              <TableCell className="whitespace-nowrap">{formatDate(p.paid_at.slice(0, 10))}</TableCell>
              <TableCell>{r ? (r.receipt_number || STATUS_WORD[r.status]) : "—"}</TableCell>
              <TableCell>
                <Badge variant="outline">{STATUS_WORD[p.status]}</Badge>
              </TableCell>
              <TableCell className="text-right tabular-nums">{formatMoney(p.amount_minor, p.currency_code)}</TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}
