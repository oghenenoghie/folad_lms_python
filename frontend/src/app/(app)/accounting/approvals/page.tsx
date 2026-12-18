import type { Metadata } from "next";
import Link from "next/link";
import { ClipboardCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { ActionButton } from "@/components/cbt/action-button";
import { ReasonDialog } from "@/components/accounting/reason-dialog";
import { getDrafts } from "@/lib/accounting/server";
import { formatDate, formatMoney } from "@/lib/accounting/format";
import { approveDraft, rejectDraft } from "@/lib/actions/accounting";
import { NoAccess } from "../no-access";

export const metadata: Metadata = { title: "Approvals" };

const FILTERS = [
  { value: "pending", label: "Waiting" },
  { value: "approved", label: "Approved" },
  { value: "rejected", label: "Rejected" },
];

export default async function ApprovalsPage({ searchParams }: { searchParams: Promise<{ status?: string }> }) {
  const { status } = await searchParams;
  const active = FILTERS.some((f) => f.value === status) ? (status as string) : "pending";
  const drafts = await getDrafts(active);

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-medium">Journal approvals</h2>
        <p className="text-sm text-muted-foreground">
          A manual journal sent for approval is posted only when a different person approves it.
        </p>
      </div>
      <nav aria-label="Filter by status" className="flex gap-2">
        {FILTERS.map((f) => (
          <Link
            key={f.value}
            href={`/accounting/approvals?status=${f.value}`}
            aria-current={active === f.value ? "page" : undefined}
            className={
              active === f.value
                ? "rounded-md bg-accent px-3 py-1.5 text-sm font-medium"
                : "rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:bg-accent/50"
            }
          >
            {f.label}
          </Link>
        ))}
      </nav>
      {drafts === null ? (
        <NoAccess what="journal approvals" />
      ) : drafts.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed py-16 text-center">
          <ClipboardCheck className="h-8 w-8 text-muted-foreground" />
          <p className="font-medium">Nothing here</p>
          <p className="text-sm text-muted-foreground">No journals match this filter.</p>
        </div>
      ) : (
        <ul className="space-y-3">
          {drafts.map((d) => {
            const total = d.lines.reduce((s, l) => s + (l.debit_minor ?? 0), 0);
            return (
              <li key={d.public_id} className="space-y-3 rounded-lg border p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-medium">{d.description}</p>
                    <p className="text-sm text-muted-foreground">
                      {formatDate(d.entry_date)} · {d.lines.length} lines · {formatMoney(total)}
                      {d.reference ? ` · ${d.reference}` : ""}
                    </p>
                  </div>
                  <Badge variant={d.status === "pending" ? "outline" : "secondary"}>
                    {d.status === "pending" ? "Waiting" : d.status === "approved" ? "Approved" : "Rejected"}
                  </Badge>
                </div>
                <ul className="space-y-1 text-sm">
                  {d.lines.map((l, i) => (
                    <li key={i} className="flex justify-between gap-4">
                      <span className="font-mono text-xs text-muted-foreground">{l.account}</span>
                      <span className="flex-1 truncate text-muted-foreground">{l.description}</span>
                      <span className="tabular-nums">
                        {l.debit_minor ? `Dr ${formatMoney(l.debit_minor)}` : `Cr ${formatMoney(l.credit_minor)}`}
                      </span>
                    </li>
                  ))}
                </ul>
                {d.decision_note && <p className="text-sm text-muted-foreground">Note: {d.decision_note}</p>}
                {d.journal && (
                  <Link href={`/accounting/journals/${d.journal}`} className="text-sm underline-offset-4 hover:underline">
                    View posted journal
                  </Link>
                )}
                {d.status === "pending" && (
                  <div className="flex gap-2">
                    <ActionButton
                      variant="default"
                      success="Journal approved and posted"
                      action={async () => {
                        "use server";
                        return approveDraft(d.public_id);
                      }}
                    >
                      Approve and post
                    </ActionButton>
                    <ReasonDialog
                      trigger="Reject"
                      title="Reject this journal"
                      description="The person who sent it will see your reason."
                      confirmLabel="Reject"
                      success="Journal rejected"
                      destructive
                      action={async (reason) => {
                        "use server";
                        return rejectDraft(d.public_id, reason);
                      }}
                    />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
