export type ChartAccount = {
  public_id: string;
  parent: string | null;
  level: number;
  is_posting: boolean;
  code: string;
  account_number: string;
  category: string;
  name: string;
  type: "asset" | "liability" | "equity" | "revenue" | "expense" | string;
  is_system: boolean;
  is_active: boolean;
};

export type Period = {
  public_id: string;
  fiscal_year: number;
  period_number: number;
  name: string;
  start_date: string;
  end_date: string;
  status: "open" | "closed" | string;
  closed_at: string | null;
  reopened_at: string | null;
  reopen_reason: string;
};

export type JournalRow = {
  public_id: string;
  entry_date: string;
  source_type: string;
  source_event: string;
  reference: string;
  description: string;
  currency_code: string;
  reversal_of: string | null;
  is_reversed: boolean;
  total_minor: number | null;
  created_at: string;
};

export type JournalLine = {
  account_code: string;
  account_number: string;
  account_name: string;
  school: string | null;
  department: string | null;
  debit_minor: number;
  credit_minor: number;
  description: string;
};

export type JournalDetail = JournalRow & { reversal_reason: string; lines: JournalLine[] };

export type DraftLine = {
  account?: string;
  debit_minor?: number;
  credit_minor?: number;
  description?: string;
};

export type JournalDraft = {
  public_id: string;
  status: "pending" | "approved" | "rejected" | string;
  entry_date: string;
  source_type: string;
  reference: string;
  description: string;
  lines: DraftLine[];
  created_by: string | null;
  created_at: string;
  decided_by: string | null;
  decided_at: string | null;
  decision_note: string;
  journal: string | null;
};

export type TrialBalance = {
  as_of: string | null;
  currency_code: string;
  rows: {
    account: string;
    code: string;
    account_number: string;
    name: string;
    type: string;
    debit_minor: number;
    credit_minor: number;
    balance_minor: number;
  }[];
  total_debit_minor: number;
  total_credit_minor: number;
  is_balanced: boolean;
};

export type StatementLine = {
  account: string;
  code: string;
  account_number: string;
  name: string;
  category: string;
  amount_minor: number;
};

export type IncomeStatement = {
  date_from: string;
  date_to: string;
  currency_code: string;
  revenue: StatementLine[];
  expenses: StatementLine[];
  total_revenue_minor: number;
  total_expenses_minor: number;
  net_income_minor: number;
};

export type BalanceSheet = {
  as_of: string;
  currency_code: string;
  assets: StatementLine[];
  liabilities: StatementLine[];
  equity: StatementLine[];
  current_earnings_minor: number;
  total_assets_minor: number;
  total_liabilities_minor: number;
  total_equity_minor: number;
  is_balanced: boolean;
};
