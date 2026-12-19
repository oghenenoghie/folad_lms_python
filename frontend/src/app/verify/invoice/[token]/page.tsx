import type { Metadata } from "next";
import { CheckCircle2, ShieldAlert, SearchX } from "lucide-react";
import { DJANGO_API_URL } from "@/lib/env";
import { formatDate, formatMoney } from "@/lib/accounting/format";
import { INVOICE_STATUS } from "@/lib/ops/labels";

export const metadata: Metadata = { title: "Verify invoice", robots: { index: false, follow: false } };

type Verified = {
  authentic: true;
  invoice_number: string;
  school_name: string;
  student_initials: string;
  total_minor: number;
  currency_code: string;
  status: string;
  issued_at: string;
  due_date: string | null;
};

async function lookup(token: string): Promise<{ kind: "ok"; data: Verified } | { kind: "altered" } | { kind: "unknown" } | { kind: "error" }> {
  if (!/^[0-9a-f-]{36}\.[A-Za-z0-9_-]{10,40}$/i.test(token)) return { kind: "unknown" };
  try {
    const res = await fetch(`${DJANGO_API_URL}/api/v1/invoices/verify/${token}`, { cache: "no-store" });
    if (res.status === 409) return { kind: "altered" };
    if (res.status === 404) return { kind: "unknown" };
    if (!res.ok) return { kind: "error" };
    const body = await res.json();
    return body.success ? { kind: "ok", data: body.data } : { kind: "error" };
  } catch {
    return { kind: "error" };
  }
}

export default async function VerifyInvoicePage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const r = await lookup(token);
  return (
    <main className="mx-auto flex min-h-screen max-w-lg flex-col justify-center gap-6 p-6">
      <h1 className="text-xl font-semibold">Invoice verification</h1>
      {r.kind === "ok" && (
        <section className="space-y-4 rounded-lg border p-6" aria-live="polite">
          <p className="flex items-center gap-2 font-medium">
            <CheckCircle2 className="h-5 w-5" /> Genuine invoice, unchanged since it was issued
          </p>
          <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
            <dt className="text-muted-foreground">Invoice</dt>
            <dd className="font-medium">{r.data.invoice_number}</dd>
            <dt className="text-muted-foreground">Issued by</dt>
            <dd>{r.data.school_name}</dd>
            <dt className="text-muted-foreground">Student</dt>
            <dd>{r.data.student_initials}</dd>
            <dt className="text-muted-foreground">Amount</dt>
            <dd className="tabular-nums">{formatMoney(r.data.total_minor, r.data.currency_code)}</dd>
            <dt className="text-muted-foreground">Issued</dt>
            <dd>{formatDate(r.data.issued_at.slice(0, 10))}</dd>
            {r.data.due_date && (
              <>
                <dt className="text-muted-foreground">Due</dt>
                <dd>{formatDate(r.data.due_date)}</dd>
              </>
            )}
            <dt className="text-muted-foreground">Status now</dt>
            <dd>{INVOICE_STATUS[r.data.status] ?? r.data.status}</dd>
          </dl>
          <p className="text-xs text-muted-foreground">Compare the invoice number and amount with your copy. Status reflects payments recorded so far.</p>
        </section>
      )}
      {r.kind === "altered" && (
        <section className="space-y-2 rounded-lg border border-destructive p-6" role="alert">
          <p className="flex items-center gap-2 font-medium">
            <ShieldAlert className="h-5 w-5" /> Do not trust this invoice
          </p>
          <p className="text-sm text-muted-foreground">The code is real but the invoice no longer matches what was issued. Its number or amount has changed. Contact the school.</p>
        </section>
      )}
      {r.kind === "unknown" && (
        <section className="space-y-2 rounded-lg border p-6" role="alert">
          <p className="flex items-center gap-2 font-medium">
            <SearchX className="h-5 w-5" /> No matching invoice
          </p>
          <p className="text-sm text-muted-foreground">This code does not match any issued invoice. It may be forged or mistyped.</p>
        </section>
      )}
      {r.kind === "error" && (
        <section className="rounded-lg border p-6 text-sm" role="alert">
          Verification is unavailable right now. Try again shortly.
        </section>
      )}
    </main>
  );
}
