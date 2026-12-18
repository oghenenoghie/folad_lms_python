import { AccountingNav } from "@/components/accounting/accounting-nav";

export default function AccountingLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-semibold">Accounting</h1>
        <p className="text-sm text-muted-foreground">Double-entry ledger. Posted entries cannot be edited, only reversed.</p>
      </div>
      <AccountingNav />
      {children}
    </div>
  );
}
