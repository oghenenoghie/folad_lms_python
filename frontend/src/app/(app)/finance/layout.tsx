import { SectionNav } from "@/components/section-nav";

const TABS = [
  { href: "/finance/invoices", label: "Invoices" },
  { href: "/finance/payments", label: "Payments" },
  { href: "/finance/refunds", label: "Refunds" },
  { href: "/finance/fees", label: "Fee structures" },
  { href: "/finance/discounts", label: "Discounts and scholarships" },
  { href: "/finance/ledger", label: "Fee ledger" },
];

export default function FinanceLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-semibold">Fees and invoices</h1>
        <p className="text-sm text-muted-foreground">Issuing an invoice posts it to the accounting ledger. An issued invoice cannot be edited, only cancelled.</p>
      </div>
      <SectionNav label="Fees sections" tabs={TABS} />
      {children}
    </div>
  );
}
