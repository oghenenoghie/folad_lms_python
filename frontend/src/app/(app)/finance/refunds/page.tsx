import type { Metadata } from "next";
import Link from "next/link";
import { Undo2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, NoAccess } from "@/components/empty-state";
import { formatDate, formatMoney } from "@/lib/accounting/format";
import { byId, getList } from "@/lib/ops/server";
import { STATUS_WORD } from "@/lib/ops/labels";
import type { Payment, Refund } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Refunds" };

export default async function RefundsPage() {
  const [refunds, payments] = await Promise.all([getList<Refund>("/api/v1/refunds"), getList<Payment>("/api/v1/payments")]);
  const pay = byId(payments);
  if (refunds === null) return <NoAccess what="refunds" />;
  if (refunds.length === 0) return <EmptyState icon={Undo2} title="No refunds" body="Refund a successful payment from its invoice." />;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Payment</TableHead>
          <TableHead>Reason</TableHead>
          <TableHead>Processed</TableHead>
          <TableHead>Status</TableHead>
          <TableHead className="text-right">Amount</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {refunds.map((r) => {
          const p = pay.get(r.payment);
          return (
            <TableRow key={r.public_id}>
              <TableCell>
                {p ? (
                  <Link href={`/finance/invoices/${p.invoice}`} className="underline-offset-4 hover:underline">
                    {p.reference}
                  </Link>
                ) : (
                  "Payment"
                )}
              </TableCell>
              <TableCell className="max-w-xs truncate">{r.reason}</TableCell>
              <TableCell className="whitespace-nowrap">{r.processed_at ? formatDate(r.processed_at.slice(0, 10)) : "—"}</TableCell>
              <TableCell>
                <Badge variant="outline">{STATUS_WORD[r.status]}</Badge>
              </TableCell>
              <TableCell className="text-right tabular-nums">{formatMoney(r.amount_minor, r.currency_code)}</TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}
