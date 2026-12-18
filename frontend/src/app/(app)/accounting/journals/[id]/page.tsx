import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ReasonDialog } from "@/components/accounting/reason-dialog";
import { getJournal } from "@/lib/accounting/server";
import { SOURCE_LABELS, formatDate, formatMoney, todayISO } from "@/lib/accounting/format";
import { reverseJournal } from "@/lib/actions/accounting";
import { NoAccess } from "../../no-access";

export const metadata: Metadata = { title: "Journal" };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export default async function JournalPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const j = await getJournal(id);
  if (!j) return <NoAccess what="this journal" />;

  const debit = j.lines.reduce((s, l) => s + l.debit_minor, 0);
  const credit = j.lines.reduce((s, l) => s + l.credit_minor, 0);
  const canReverse = !j.is_reversed && !j.reversal_of && j.source_type !== "year_end_close";

  return (
    <div className="space-y-6">
      <Link href="/accounting/journals" className="text-sm text-muted-foreground hover:underline">
        ← All journals
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h2 className="text-lg font-medium">{j.description}</h2>
          <p className="text-sm text-muted-foreground">
            {formatDate(j.entry_date)} · {SOURCE_LABELS[j.source_type] ?? j.source_type}
            {j.reference ? ` · ${j.reference}` : ""}
          </p>
          <div className="flex gap-2 pt-1">
            {j.is_reversed && <Badge variant="secondary">Reversed</Badge>}
            {j.reversal_of && (
              <Badge variant="outline">
                Reversal of{" "}
                <Link href={`/accounting/journals/${j.reversal_of}`} className="ml-1 underline">
                  original
                </Link>
              </Badge>
            )}
          </div>
        </div>
        {canReverse && (
          <ReasonDialog
            trigger="Reverse journal"
            title="Reverse this journal"
            description="Posts a mirrored entry. The original stays on the record and cannot be reversed twice."
            confirmLabel="Reverse"
            withDate
            defaultDate={todayISO()}
            success="Journal reversed"
            destructive
            action={async (reason, date) => {
              "use server";
              return reverseJournal(id, date, reason);
            }}
          />
        )}
      </div>
      {j.reversal_reason && (
        <p className="rounded-md border bg-muted/30 p-3 text-sm">
          <span className="font-medium">Reason for reversal:</span> {j.reversal_reason}
        </p>
      )}
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Account</TableHead>
            <TableHead>Note</TableHead>
            <TableHead className="text-right">Debit</TableHead>
            <TableHead className="text-right">Credit</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {j.lines.map((l, i) => (
            <TableRow key={i}>
              <TableCell>
                <span className="font-mono text-xs text-muted-foreground">{l.account_number}</span> {l.account_name}
              </TableCell>
              <TableCell className="text-muted-foreground">{l.description}</TableCell>
              <TableCell className="text-right tabular-nums">{l.debit_minor ? formatMoney(l.debit_minor, j.currency_code) : ""}</TableCell>
              <TableCell className="text-right tabular-nums">{l.credit_minor ? formatMoney(l.credit_minor, j.currency_code) : ""}</TableCell>
            </TableRow>
          ))}
        </TableBody>
        <TableFooter>
          <TableRow>
            <TableCell colSpan={2} className="font-medium">
              Total
            </TableCell>
            <TableCell className="text-right font-medium tabular-nums">{formatMoney(debit, j.currency_code)}</TableCell>
            <TableCell className="text-right font-medium tabular-nums">{formatMoney(credit, j.currency_code)}</TableCell>
          </TableRow>
        </TableFooter>
      </Table>
    </div>
  );
}
