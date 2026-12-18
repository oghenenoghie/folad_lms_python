import type { Metadata } from "next";
import Link from "next/link";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Table, TableBody, TableCell, TableFooter, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getBalanceSheet, getIncomeStatement, getTrialBalance } from "@/lib/accounting/server";
import { TYPE_LABELS, formatDate, formatMoney, todayISO, yearStartISO } from "@/lib/accounting/format";
import type { StatementLine } from "@/lib/accounting/types";
import { NoAccess } from "../no-access";

export const metadata: Metadata = { title: "Reports" };

const REPORTS = [
  { value: "trial", label: "Trial balance" },
  { value: "income", label: "Income statement" },
  { value: "balance", label: "Balance sheet" },
];
const ISO = /^\d{4}-\d{2}-\d{2}$/;

type SP = { r?: string; as_of?: string; from?: string; to?: string };

function Section({ title, lines, total, currency }: { title: string; lines: StatementLine[]; total: number; currency: string }) {
  return (
    <>
      <TableRow className="bg-muted/40">
        <TableCell colSpan={2} className="font-medium">
          {title}
        </TableCell>
      </TableRow>
      {lines.map((l) => (
        <TableRow key={l.account}>
          <TableCell>
            <span className="font-mono text-xs text-muted-foreground">{l.account_number}</span> {l.name}
          </TableCell>
          <TableCell className="text-right tabular-nums">{formatMoney(l.amount_minor, currency)}</TableCell>
        </TableRow>
      ))}
      <TableRow>
        <TableCell className="font-medium">Total {title.toLowerCase()}</TableCell>
        <TableCell className="text-right font-medium tabular-nums">{formatMoney(total, currency)}</TableCell>
      </TableRow>
    </>
  );
}

export default async function ReportsPage({ searchParams }: { searchParams: Promise<SP> }) {
  const sp = await searchParams;
  const active = REPORTS.some((r) => r.value === sp.r) ? (sp.r as string) : "trial";
  const asOf = sp.as_of && ISO.test(sp.as_of) ? sp.as_of : todayISO();
  const from = sp.from && ISO.test(sp.from) ? sp.from : yearStartISO();
  const to = sp.to && ISO.test(sp.to) ? sp.to : todayISO();

  const tb = active === "trial" ? await getTrialBalance(asOf) : null;
  const is = active === "income" ? await getIncomeStatement(from, to) : null;
  const bs = active === "balance" ? await getBalanceSheet(asOf) : null;
  const data = tb ?? is ?? bs;

  return (
    <div className="space-y-4">
      <nav aria-label="Report" className="flex flex-wrap gap-2">
        {REPORTS.map((r) => (
          <Link
            key={r.value}
            href={`/accounting/reports?r=${r.value}`}
            aria-current={active === r.value ? "page" : undefined}
            className={
              active === r.value
                ? "rounded-md bg-accent px-3 py-1.5 text-sm font-medium"
                : "rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:bg-accent/50"
            }
          >
            {r.label}
          </Link>
        ))}
      </nav>

      <form className="flex flex-wrap items-end gap-3" method="get">
        <input type="hidden" name="r" value={active} />
        {active === "income" ? (
          <>
            <div className="space-y-1">
              <Label htmlFor="from">From</Label>
              <Input id="from" name="from" type="date" defaultValue={from} />
            </div>
            <div className="space-y-1">
              <Label htmlFor="to">To</Label>
              <Input id="to" name="to" type="date" defaultValue={to} />
            </div>
          </>
        ) : (
          <div className="space-y-1">
            <Label htmlFor="as_of">As of</Label>
            <Input id="as_of" name="as_of" type="date" defaultValue={asOf} />
          </div>
        )}
        <Button type="submit" variant="outline">
          Update
        </Button>
      </form>

      {data === null ? (
        <NoAccess what="accounting reports" />
      ) : tb ? (
        <>
          <div className="flex items-center gap-2">
            <Badge variant={tb.is_balanced ? "outline" : "destructive"}>{tb.is_balanced ? "Balanced" : "Out of balance"}</Badge>
            <span className="text-sm text-muted-foreground">As of {formatDate(asOf)}</span>
          </div>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-24">Number</TableHead>
                <TableHead>Account</TableHead>
                <TableHead>Type</TableHead>
                <TableHead className="text-right">Debit</TableHead>
                <TableHead className="text-right">Credit</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {tb.rows.map((r) => (
                <TableRow key={r.account}>
                  <TableCell className="font-mono text-sm">{r.account_number}</TableCell>
                  <TableCell>{r.name}</TableCell>
                  <TableCell>{TYPE_LABELS[r.type] ?? r.type}</TableCell>
                  <TableCell className="text-right tabular-nums">{r.debit_minor ? formatMoney(r.debit_minor, tb.currency_code) : ""}</TableCell>
                  <TableCell className="text-right tabular-nums">{r.credit_minor ? formatMoney(r.credit_minor, tb.currency_code) : ""}</TableCell>
                </TableRow>
              ))}
            </TableBody>
            <TableFooter>
              <TableRow>
                <TableCell colSpan={3} className="font-medium">
                  Total
                </TableCell>
                <TableCell className="text-right font-medium tabular-nums">{formatMoney(tb.total_debit_minor, tb.currency_code)}</TableCell>
                <TableCell className="text-right font-medium tabular-nums">{formatMoney(tb.total_credit_minor, tb.currency_code)}</TableCell>
              </TableRow>
            </TableFooter>
          </Table>
        </>
      ) : is ? (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>
                {formatDate(is.date_from)} to {formatDate(is.date_to)}
              </TableHead>
              <TableHead className="text-right">Amount</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <Section title="Revenue" lines={is.revenue} total={is.total_revenue_minor} currency={is.currency_code} />
            <Section title="Expenses" lines={is.expenses} total={is.total_expenses_minor} currency={is.currency_code} />
          </TableBody>
          <TableFooter>
            <TableRow>
              <TableCell className="font-medium">{is.net_income_minor < 0 ? "Net loss" : "Net income"}</TableCell>
              <TableCell className="text-right font-medium tabular-nums">{formatMoney(is.net_income_minor, is.currency_code)}</TableCell>
            </TableRow>
          </TableFooter>
        </Table>
      ) : bs ? (
        <>
          <div className="flex items-center gap-2">
            <Badge variant={bs.is_balanced ? "outline" : "destructive"}>
              {bs.is_balanced ? "Assets equal liabilities plus equity" : "Out of balance"}
            </Badge>
          </div>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>As of {formatDate(bs.as_of)}</TableHead>
                <TableHead className="text-right">Amount</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <Section title="Assets" lines={bs.assets} total={bs.total_assets_minor} currency={bs.currency_code} />
              <Section title="Liabilities" lines={bs.liabilities} total={bs.total_liabilities_minor} currency={bs.currency_code} />
              <TableRow className="bg-muted/40">
                <TableCell colSpan={2} className="font-medium">
                  Equity
                </TableCell>
              </TableRow>
              {bs.equity.map((l) => (
                <TableRow key={l.account}>
                  <TableCell>
                    <span className="font-mono text-xs text-muted-foreground">{l.account_number}</span> {l.name}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{formatMoney(l.amount_minor, bs.currency_code)}</TableCell>
                </TableRow>
              ))}
              <TableRow>
                <TableCell>Current earnings (not yet closed)</TableCell>
                <TableCell className="text-right tabular-nums">{formatMoney(bs.current_earnings_minor, bs.currency_code)}</TableCell>
              </TableRow>
              <TableRow>
                <TableCell className="font-medium">Total equity</TableCell>
                <TableCell className="text-right font-medium tabular-nums">{formatMoney(bs.total_equity_minor, bs.currency_code)}</TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </>
      ) : null}
    </div>
  );
}
