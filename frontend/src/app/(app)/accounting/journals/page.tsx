import type { Metadata } from "next";
import Link from "next/link";
import { BookOpen, Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getJournals } from "@/lib/accounting/server";
import { SOURCE_LABELS, formatDate, formatMoney } from "@/lib/accounting/format";
import { NoAccess } from "../no-access";

export const metadata: Metadata = { title: "Journals" };

export default async function JournalsPage() {
  const journals = await getJournals();
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-medium">Journals</h2>
        <Button asChild size="sm">
          <Link href="/accounting/journals/new">
            <Plus className="h-4 w-4" /> New journal
          </Link>
        </Button>
      </div>
      {journals === null ? (
        <NoAccess what="journals" />
      ) : journals.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed py-16 text-center">
          <BookOpen className="h-8 w-8 text-muted-foreground" />
          <p className="font-medium">No journals yet</p>
          <p className="text-sm text-muted-foreground">Fee invoices and payments post here automatically.</p>
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Date</TableHead>
              <TableHead>Description</TableHead>
              <TableHead>Source</TableHead>
              <TableHead className="text-right">Amount</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {journals.map((j) => (
              <TableRow key={j.public_id}>
                <TableCell className="whitespace-nowrap">{formatDate(j.entry_date)}</TableCell>
                <TableCell className="max-w-md truncate">
                  <Link href={`/accounting/journals/${j.public_id}`} className="font-medium underline-offset-4 hover:underline">
                    {j.description}
                  </Link>
                  {j.reference && <span className="ml-2 text-xs text-muted-foreground">{j.reference}</span>}
                </TableCell>
                <TableCell>{SOURCE_LABELS[j.source_type] ?? j.source_type}</TableCell>
                <TableCell className="text-right tabular-nums">{formatMoney(j.total_minor, j.currency_code)}</TableCell>
                <TableCell>
                  {j.is_reversed ? (
                    <Badge variant="secondary">Reversed</Badge>
                  ) : j.reversal_of ? (
                    <Badge variant="outline">Reversal</Badge>
                  ) : (
                    <Badge variant="outline">Posted</Badge>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
