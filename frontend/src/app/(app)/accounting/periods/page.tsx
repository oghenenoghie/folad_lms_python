import type { Metadata } from "next";
import { CalendarDays } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ActionButton } from "@/components/cbt/action-button";
import { ReasonDialog } from "@/components/accounting/reason-dialog";
import { CloseYear, GeneratePeriods } from "@/components/accounting/period-tools";
import { getPeriods } from "@/lib/accounting/server";
import { formatDate, todayISO } from "@/lib/accounting/format";
import { closePeriod, reopenPeriod } from "@/lib/actions/accounting";
import { NoAccess } from "../no-access";

export const metadata: Metadata = { title: "Periods" };

export default async function PeriodsPage() {
  const periods = await getPeriods();
  const years = periods ? [...new Set(periods.map((p) => p.fiscal_year))].sort() : [];
  const defaultYear = Number(todayISO().slice(0, 4));

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-medium">Accounting periods</h2>
        <p className="text-sm text-muted-foreground">Nothing can be posted into a closed period. Once periods exist, dates outside them are refused.</p>
      </div>
      <GeneratePeriods defaultYear={defaultYear} />
      {periods === null ? (
        <NoAccess what="accounting periods" />
      ) : periods.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed py-16 text-center">
          <CalendarDays className="h-8 w-8 text-muted-foreground" />
          <p className="font-medium">No periods yet</p>
          <p className="text-sm text-muted-foreground">Create a fiscal year above to start posting.</p>
        </div>
      ) : (
        <>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Year</TableHead>
                <TableHead>Period</TableHead>
                <TableHead>Dates</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="w-40" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {periods.map((p) => (
                <TableRow key={p.public_id}>
                  <TableCell className="tabular-nums">{p.fiscal_year}</TableCell>
                  <TableCell>{p.name}</TableCell>
                  <TableCell className="whitespace-nowrap">
                    {formatDate(p.start_date)} – {formatDate(p.end_date)}
                  </TableCell>
                  <TableCell>
                    <Badge variant={p.status === "open" ? "outline" : "secondary"}>{p.status === "open" ? "Open" : "Closed"}</Badge>
                    {p.reopen_reason && <span className="ml-2 text-xs text-muted-foreground">Reopened: {p.reopen_reason}</span>}
                  </TableCell>
                  <TableCell className="text-right">
                    {p.status === "open" ? (
                      <ActionButton
                        success="Period closed"
                        action={async () => {
                          "use server";
                          return closePeriod(p.public_id);
                        }}
                      >
                        Close
                      </ActionButton>
                    ) : (
                      <ReasonDialog
                        trigger="Reopen"
                        title={`Reopen ${p.name}`}
                        description="Reopening lets entries be posted into this period again. The reason is recorded."
                        confirmLabel="Reopen"
                        success="Period reopened"
                        action={async (reason) => {
                          "use server";
                          return reopenPeriod(p.public_id, reason);
                        }}
                      />
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <section className="space-y-2 border-t pt-4">
            <h3 className="font-medium">Year-end close</h3>
            <CloseYear years={years} />
          </section>
        </>
      )}
    </div>
  );
}
