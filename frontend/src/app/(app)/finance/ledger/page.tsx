import type { Metadata } from "next";
import { BookOpen } from "lucide-react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, NoAccess } from "@/components/empty-state";
import { formatDate, formatMoney } from "@/lib/accounting/format";
import { getList } from "@/lib/ops/server";
import type { LedgerEntry } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Fee ledger" };

export default async function LedgerPage() {
  const rows = await getList<LedgerEntry>("/api/v1/ledger-entries");
  if (rows === null) return <NoAccess what="the fee ledger" />;
  if (rows.length === 0) return <EmptyState icon={BookOpen} title="No ledger entries" body="Entries appear when invoices are issued and payments are recorded." />;
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">Read-only fee sub-ledger. The general ledger is under Accounting.</p>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Date</TableHead>
            <TableHead>Description</TableHead>
            <TableHead>Source</TableHead>
            <TableHead className="text-right">Debit</TableHead>
            <TableHead className="text-right">Credit</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((r) => (
            <TableRow key={r.public_id}>
              <TableCell className="whitespace-nowrap">{formatDate(r.created_at.slice(0, 10))}</TableCell>
              <TableCell>{r.description || "—"}</TableCell>
              <TableCell>{r.ref_type}</TableCell>
              <TableCell className="text-right tabular-nums">{r.debit_minor ? formatMoney(r.debit_minor, r.currency_code) : ""}</TableCell>
              <TableCell className="text-right tabular-nums">{r.credit_minor ? formatMoney(r.credit_minor, r.currency_code) : ""}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
