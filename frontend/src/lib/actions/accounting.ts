"use server";

import { revalidatePath } from "next/cache";
import { authorizedDjangoFetch } from "@/lib/session";
import { toActionResult, type ActionResult } from "@/lib/action-result";
import { parseMinor } from "@/lib/accounting/format";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const DATE = /^\d{4}-\d{2}-\d{2}$/;

const fail = (message: string) => ({ success: false, message, errors: null, data: null }) as ActionResult;

async function send(path: string, body?: unknown): Promise<ActionResult> {
  const res = await authorizedDjangoFetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return toActionResult(res);
}

export type JournalInput = {
  mode: "post" | "draft";
  entry_date: string;
  description: string;
  reference: string;
  lines: { account: string; debit: string; credit: string; description: string }[];
};

/** Validates on the server too: the client check is a convenience only. */
export async function submitJournal(input: JournalInput): Promise<ActionResult<{ public_id: string }>> {
  if (!DATE.test(input.entry_date)) return fail("Choose a valid date.") as ActionResult<{ public_id: string }>;
  const description = input.description.trim();
  if (!description) return fail("Add a description.") as ActionResult<{ public_id: string }>;
  const lines = [];
  let debit = 0;
  let credit = 0;
  for (const l of input.lines) {
    const d = parseMinor(l.debit);
    const c = parseMinor(l.credit);
    if (d === null || c === null) return fail("Amounts must be numbers with at most two decimals.") as ActionResult<{ public_id: string }>;
    if (!l.account && d === 0 && c === 0) continue;
    if (!/^[\w.-]{1,64}$/.test(l.account)) return fail("Choose an account on every line.") as ActionResult<{ public_id: string }>;
    if ((d > 0) === (c > 0)) return fail("Each line needs either a debit or a credit, not both.") as ActionResult<{ public_id: string }>;
    debit += d;
    credit += c;
    lines.push({ account: l.account, debit_minor: d, credit_minor: c, description: l.description.slice(0, 500) });
  }
  if (lines.length < 2) return fail("A journal needs at least two lines.") as ActionResult<{ public_id: string }>;
  if (debit !== credit) return fail("Debits and credits must be equal.") as ActionResult<{ public_id: string }>;

  const path = input.mode === "draft" ? "/api/v1/accounting/journal-drafts" : "/api/v1/accounting/journals";
  const r = (await send(path, {
    source_type: "manual",
    entry_date: input.entry_date,
    description,
    reference: input.reference.slice(0, 255),
    lines,
  })) as ActionResult<{ public_id: string }>;
  if (r.success) {
    revalidatePath("/accounting/journals");
    revalidatePath("/accounting/approvals");
  }
  return r;
}

function reasonOk(reason: string) {
  const r = reason.trim();
  return r.length >= 5 && r.length <= 500 ? r : null;
}

export async function approveDraft(id: string) {
  if (!UUID.test(id)) return fail("Invalid request.");
  const r = await send(`/api/v1/accounting/journal-drafts/${id}/approve`);
  if (r.success) {
    revalidatePath("/accounting/approvals");
    revalidatePath("/accounting/journals");
  }
  return r;
}

export async function rejectDraft(id: string, reason: string) {
  const text = reasonOk(reason);
  if (!UUID.test(id) || !text) return fail("Give a reason of at least 5 characters.");
  const r = await send(`/api/v1/accounting/journal-drafts/${id}/reject`, { reason: text });
  if (r.success) revalidatePath("/accounting/approvals");
  return r;
}

export async function reverseJournal(id: string, reversalDate: string, reason: string) {
  const text = reasonOk(reason);
  if (!UUID.test(id) || !DATE.test(reversalDate) || !text) return fail("Choose a date and give a reason of at least 5 characters.");
  const r = await send(`/api/v1/accounting/journals/${id}/reverse`, { reversal_date: reversalDate, reason: text });
  if (r.success) {
    revalidatePath("/accounting/journals");
    revalidatePath(`/accounting/journals/${id}`);
  }
  return r;
}

export async function closePeriod(id: string) {
  if (!UUID.test(id)) return fail("Invalid request.");
  const r = await send(`/api/v1/accounting/periods/${id}/close`);
  if (r.success) revalidatePath("/accounting/periods");
  return r;
}

export async function reopenPeriod(id: string, reason: string) {
  const text = reasonOk(reason);
  if (!UUID.test(id) || !text) return fail("Give a reason of at least 5 characters.");
  const r = await send(`/api/v1/accounting/periods/${id}/reopen`, { reason: text });
  if (r.success) revalidatePath("/accounting/periods");
  return r;
}

export async function generatePeriods(fiscalYear: number, startMonth: number) {
  if (!Number.isInteger(fiscalYear) || fiscalYear < 1990 || fiscalYear > 2200) return fail("Enter a valid fiscal year.");
  if (!Number.isInteger(startMonth) || startMonth < 1 || startMonth > 12) return fail("Choose a start month.");
  const r = await send("/api/v1/accounting/periods/generate", { fiscal_year: fiscalYear, start_month: startMonth });
  if (r.success) revalidatePath("/accounting/periods");
  return r;
}

export async function closeFiscalYear(fiscalYear: number) {
  if (!Number.isInteger(fiscalYear) || fiscalYear < 1990 || fiscalYear > 2200) return fail("Enter a valid fiscal year.");
  const r = await send("/api/v1/accounting/periods/close-year", { fiscal_year: fiscalYear });
  if (r.success) {
    revalidatePath("/accounting/periods");
    revalidatePath("/accounting/journals");
  }
  return r;
}

export async function seedChart() {
  const r = await send("/api/v1/accounting/accounts/seed", { include_optional: false });
  if (r.success) revalidatePath("/accounting/accounts");
  return r;
}
