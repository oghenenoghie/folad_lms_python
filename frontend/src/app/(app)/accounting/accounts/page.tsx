import type { Metadata } from "next";
import Link from "next/link";
import { Landmark } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ActionButton } from "@/components/cbt/action-button";
import { getAccounts } from "@/lib/accounting/server";
import { TYPE_LABELS } from "@/lib/accounting/format";
import { seedChart } from "@/lib/actions/accounting";
import { NoAccess } from "../no-access";

export const metadata: Metadata = { title: "Chart of accounts" };

const FILTERS = ["", "asset", "liability", "equity", "revenue", "expense"];

export default async function AccountsPage({ searchParams }: { searchParams: Promise<{ type?: string }> }) {
  const { type } = await searchParams;
  const active = FILTERS.includes(type ?? "") ? (type ?? "") : "";
  const accounts = await getAccounts(active ? { type: active } : {});

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-medium">Chart of accounts</h2>
        {accounts !== null && accounts.length === 0 && !active && (
          <ActionButton variant="default" success="Default chart added" action={seedChart}>
            Add the default chart
          </ActionButton>
        )}
      </div>
      <p className="rounded-md border bg-muted/30 p-3 text-sm text-muted-foreground">
        The default chart has not been reviewed by an accountant. Check it before relying on any report.
      </p>
      <nav aria-label="Filter by type" className="flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <Link
            key={f || "all"}
            href={f ? `/accounting/accounts?type=${f}` : "/accounting/accounts"}
            aria-current={active === f ? "page" : undefined}
            className={
              active === f
                ? "rounded-md bg-accent px-3 py-1.5 text-sm font-medium"
                : "rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:bg-accent/50"
            }
          >
            {f ? TYPE_LABELS[f] : "All"}
          </Link>
        ))}
      </nav>
      {accounts === null ? (
        <NoAccess what="the chart of accounts" />
      ) : accounts.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed py-16 text-center">
          <Landmark className="h-8 w-8 text-muted-foreground" />
          <p className="font-medium">No accounts</p>
          <p className="text-sm text-muted-foreground">Nothing matches this filter.</p>
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-24">Number</TableHead>
              <TableHead>Name</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Kind</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {accounts.map((a) => (
              <TableRow key={a.public_id}>
                <TableCell className="font-mono text-sm">{a.account_number}</TableCell>
                <TableCell style={{ paddingLeft: `${0.5 + (a.level - 1) * 1.25}rem` }} className={a.is_posting ? "" : "font-medium"}>
                  {a.name}
                </TableCell>
                <TableCell>{TYPE_LABELS[a.type] ?? a.type}</TableCell>
                <TableCell>{a.is_posting ? "Posting" : "Group"}</TableCell>
                <TableCell>
                  {a.is_active ? <Badge variant="outline">Active</Badge> : <Badge variant="secondary">Inactive</Badge>}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
