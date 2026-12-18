"use client";

import { useMemo, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Loader2, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { formatMoney, parseMinor } from "@/lib/accounting/format";
import { submitJournal } from "@/lib/actions/accounting";
import type { ChartAccount } from "@/lib/accounting/types";

type Line = { account: string; debit: string; credit: string; description: string };
const blank = (): Line => ({ account: "", debit: "", credit: "", description: "" });

export function JournalForm({
  accounts,
  canPost,
  canDraft,
  today,
}: {
  accounts: ChartAccount[];
  canPost: boolean;
  canDraft: boolean;
  today: string;
}) {
  const router = useRouter();
  const [date, setDate] = useState(today);
  const [description, setDescription] = useState("");
  const [reference, setReference] = useState("");
  const [lines, setLines] = useState<Line[]>([blank(), blank()]);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  const posting = useMemo(() => accounts.filter((a) => a.is_posting && a.is_active), [accounts]);
  const totals = useMemo(() => {
    let debit = 0;
    let credit = 0;
    let bad = false;
    for (const l of lines) {
      const d = parseMinor(l.debit);
      const c = parseMinor(l.credit);
      if (d === null || c === null) bad = true;
      else {
        debit += d;
        credit += c;
      }
    }
    return { debit, credit, bad };
  }, [lines]);
  const balanced = !totals.bad && totals.debit > 0 && totals.debit === totals.credit;

  const update = (i: number, patch: Partial<Line>) =>
    setLines((ls) => ls.map((l, idx) => (idx === i ? { ...l, ...patch } : l)));

  const submit = (mode: "post" | "draft") =>
    start(async () => {
      setError(null);
      const r = await submitJournal({ mode, entry_date: date, description, reference, lines });
      if (r.success) {
        toast.success(mode === "post" ? "Journal posted" : "Draft sent for approval");
        router.push(mode === "post" ? "/accounting/journals" : "/accounting/approvals");
        router.refresh();
      } else {
        setError(r.message ?? "That did not work. Try again.");
      }
    });

  return (
    <form
      className="space-y-6"
      onSubmit={(e) => {
        e.preventDefault();
        submit(canPost ? "post" : "draft");
      }}
    >
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="space-y-2">
          <Label htmlFor="j-date">Date</Label>
          <Input id="j-date" type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
        </div>
        <div className="space-y-2 sm:col-span-2">
          <Label htmlFor="j-desc">Description</Label>
          <Input id="j-desc" required maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
        </div>
        <div className="space-y-2 sm:col-span-3">
          <Label htmlFor="j-ref">Reference (optional)</Label>
          <Input id="j-ref" maxLength={255} value={reference} onChange={(e) => setReference(e.target.value)} />
        </div>
      </div>

      <div className="relative overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-muted/50 text-left">
            <tr>
              <th className="px-3 py-2 font-medium">Account</th>
              <th className="px-3 py-2 font-medium">Line note</th>
              <th className="w-36 px-3 py-2 text-right font-medium">Debit</th>
              <th className="w-36 px-3 py-2 text-right font-medium">Credit</th>
              <th className="w-10 px-3 py-2">
                <span className="sr-only">Remove</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {lines.map((l, i) => (
              <tr key={i} className="border-t align-top">
                <td className="px-3 py-2">
                  <select
                    aria-label={`Line ${i + 1} account`}
                    className="h-9 w-full min-w-48 rounded-md border bg-background px-2"
                    value={l.account}
                    onChange={(e) => update(i, { account: e.target.value })}
                  >
                    <option value="">Select account</option>
                    {posting.map((a) => (
                      <option key={a.public_id} value={a.code}>
                        {a.account_number} · {a.name}
                      </option>
                    ))}
                  </select>
                </td>
                <td className="px-3 py-2">
                  <Input
                    aria-label={`Line ${i + 1} note`}
                    maxLength={500}
                    value={l.description}
                    onChange={(e) => update(i, { description: e.target.value })}
                  />
                </td>
                <td className="px-3 py-2">
                  <Input
                    aria-label={`Line ${i + 1} debit`}
                    inputMode="decimal"
                    className="text-right tabular-nums"
                    value={l.debit}
                    onChange={(e) => update(i, { debit: e.target.value, credit: e.target.value ? "" : l.credit })}
                  />
                </td>
                <td className="px-3 py-2">
                  <Input
                    aria-label={`Line ${i + 1} credit`}
                    inputMode="decimal"
                    className="text-right tabular-nums"
                    value={l.credit}
                    onChange={(e) => update(i, { credit: e.target.value, debit: e.target.value ? "" : l.debit })}
                  />
                </td>
                <td className="px-3 py-2">
                  <Button
                    type="button"
                    size="icon"
                    variant="ghost"
                    aria-label={`Remove line ${i + 1}`}
                    disabled={lines.length <= 2}
                    onClick={() => setLines((ls) => ls.filter((_, idx) => idx !== i))}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="border-t bg-muted/30 font-medium">
              <td className="px-3 py-2" colSpan={2}>
                <Button type="button" size="sm" variant="ghost" onClick={() => setLines((ls) => [...ls, blank()])}>
                  <Plus className="h-4 w-4" /> Add line
                </Button>
              </td>
              <td className="px-3 py-2 text-right tabular-nums">{formatMoney(totals.debit)}</td>
              <td className="px-3 py-2 text-right tabular-nums">{formatMoney(totals.credit)}</td>
              <td />
            </tr>
          </tfoot>
        </table>
      </div>

      <p aria-live="polite" className={balanced ? "text-sm text-muted-foreground" : "text-sm font-medium"}>
        {totals.bad
          ? "Check the amounts: use numbers with at most two decimals."
          : balanced
            ? "Debits equal credits."
            : `Out of balance by ${formatMoney(Math.abs(totals.debit - totals.credit))}.`}
      </p>

      {error && (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      <div className="flex flex-wrap gap-2">
        {canPost && (
          <Button type="submit" disabled={!balanced || pending}>
            {pending && <Loader2 className="h-4 w-4 animate-spin" />}
            Post journal
          </Button>
        )}
        {canDraft && (
          <Button type="button" variant={canPost ? "outline" : "default"} disabled={!balanced || pending} onClick={() => submit("draft")}>
            Send for approval
          </Button>
        )}
      </div>
    </form>
  );
}
