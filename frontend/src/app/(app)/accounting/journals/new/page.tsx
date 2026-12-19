import type { Metadata } from "next";
import { JournalForm } from "@/components/accounting/journal-form";
import { getAccounts } from "@/lib/accounting/server";
import { todayISO } from "@/lib/accounting/format";
import { NoAccess } from "../../no-access";

export const metadata: Metadata = { title: "New journal" };

export default async function NewJournalPage() {
  const accounts = await getAccounts();
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-lg font-medium">New manual journal</h2>
        <p className="text-sm text-muted-foreground">
          &quot;Post journal&quot; needs posting permission and goes straight to the ledger. &quot;Send for approval&quot; needs a second
          person to approve it first.
        </p>
      </div>
      {accounts === null ? (
        <NoAccess what="the chart of accounts" />
      ) : (
        <JournalForm accounts={accounts} canPost canDraft today={todayISO()} />
      )}
    </div>
  );
}
