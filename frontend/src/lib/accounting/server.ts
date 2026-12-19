import "server-only";
import { djangoFetch } from "@/lib/session";
import type { Envelope, Paginated } from "@/lib/api-types";
import type {
  BalanceSheet,
  ChartAccount,
  IncomeStatement,
  JournalDetail,
  JournalDraft,
  JournalRow,
  Period,
  TrialBalance,
} from "@/lib/accounting/types";

async function getData<T>(path: string): Promise<T | null> {
  const res = await djangoFetch(path);
  if (!res.ok) return null;
  const body: Envelope<T> = await res.json();
  return body.success ? body.data : null;
}

const q = (params: Record<string, string | undefined>) => {
  const s = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) s.set(k, v);
  const out = s.toString();
  return out ? `?${out}` : "";
};

export async function getAccounts(params: { type?: string; q?: string } = {}) {
  const data = await getData<Paginated<ChartAccount>>(`/api/v1/accounting/accounts${q({ page_size: "200", ...params })}`);
  return data ? data.results : null;
}

export async function getPeriods(fiscalYear?: string) {
  const data = await getData<{ results: Period[] }>(`/api/v1/accounting/periods${q({ fiscal_year: fiscalYear })}`);
  return data ? data.results : null;
}

export async function getJournals(params: { source_type?: string; date_from?: string; date_to?: string } = {}) {
  const data = await getData<Paginated<JournalRow>>(`/api/v1/accounting/journals${q({ page_size: "100", ...params })}`);
  return data ? data.results : null;
}

export const getJournal = (id: string) => getData<JournalDetail>(`/api/v1/accounting/journals/${id}`);

export async function getDrafts(status?: string) {
  const data = await getData<{ results: JournalDraft[] }>(`/api/v1/accounting/journal-drafts${q({ status })}`);
  return data ? data.results : null;
}

export const getTrialBalance = (asOf?: string) =>
  getData<TrialBalance>(`/api/v1/accounting/reports/trial-balance${q({ as_of: asOf })}`);
export const getIncomeStatement = (from: string, to: string) =>
  getData<IncomeStatement>(`/api/v1/accounting/reports/income-statement${q({ date_from: from, date_to: to })}`);
export const getBalanceSheet = (asOf: string) =>
  getData<BalanceSheet>(`/api/v1/accounting/reports/balance-sheet${q({ as_of: asOf })}`);
