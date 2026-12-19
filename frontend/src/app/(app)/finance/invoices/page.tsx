import type { Metadata } from "next";
import Link from "next/link";
import { FileText, Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { FilterLinks } from "@/components/filter-links";
import { EmptyState, NoAccess } from "@/components/empty-state";
import { ResourceDialog } from "@/components/resources/resource-dialog";
import { formatDate, formatMoney } from "@/lib/accounting/format";
import { getList, getLookups, studentName } from "@/lib/ops/server";
import { INVOICE_STATUS } from "@/lib/ops/labels";
import type { Invoice } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Invoices" };

const FILTERS = [{ value: "", label: "All" }, ...Object.entries(INVOICE_STATUS).map(([value, label]) => ({ value, label }))];

export default async function InvoicesPage({ searchParams }: { searchParams: Promise<{ status?: string }> }) {
  const { status } = await searchParams;
  const active = FILTERS.some((f) => f.value === status) ? (status ?? "") : "";
  const [invoices, lk] = await Promise.all([getList<Invoice>("/api/v1/invoices", { status: active }), getLookups()]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <FilterLinks base="/finance/invoices" param="status" active={active} options={FILTERS} label="Filter by status" />
        <ResourceDialog
          resource="invoice"
          title="New invoice"
          description="The invoice starts as a draft. Add lines, then issue it."
          refs={{ student: lk.studentRefs, term: lk.termRefs }}
          variant="default"
          trigger={
            <>
              <Plus className="h-4 w-4" /> New invoice
            </>
          }
        />
      </div>
      {invoices === null ? (
        <NoAccess what="invoices" />
      ) : invoices.length === 0 ? (
        <EmptyState icon={FileText} title="No invoices" body="Create an invoice for a student, add the fee lines, then issue it." />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Number</TableHead>
              <TableHead>Student</TableHead>
              <TableHead>Term</TableHead>
              <TableHead>Due</TableHead>
              <TableHead className="text-right">Total</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {invoices.map((i) => (
              <TableRow key={i.public_id}>
                <TableCell>
                  <Link href={`/finance/invoices/${i.public_id}`} className="font-medium underline-offset-4 hover:underline">
                    {i.invoice_number}
                  </Link>
                </TableCell>
                <TableCell>{studentName(lk.students.get(i.student))}</TableCell>
                <TableCell>{lk.terms.get(i.term) ? lk.termLabel(lk.terms.get(i.term)!) : "—"}</TableCell>
                <TableCell className="whitespace-nowrap">{i.due_date ? formatDate(i.due_date) : "—"}</TableCell>
                <TableCell className="text-right tabular-nums">{formatMoney(i.total_minor, i.currency_code)}</TableCell>
                <TableCell>
                  <Badge variant={i.status === "paid" ? "default" : i.status === "cancelled" ? "secondary" : "outline"}>{INVOICE_STATUS[i.status]}</Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
