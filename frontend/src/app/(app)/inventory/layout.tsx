import { SectionNav } from "@/components/section-nav";

const TABS = [
  { href: "/inventory/items", label: "Items" },
  { href: "/inventory/orders", label: "Purchase orders" },
  { href: "/inventory/suppliers", label: "Suppliers" },
  { href: "/inventory/movements", label: "Stock movements" },
];

export default function InventoryLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-semibold">Inventory and purchases</h1>
        <p className="text-sm text-muted-foreground">Stock is changed only by receiving a purchase order or recording a movement. Purchases are not yet posted to the accounting ledger.</p>
      </div>
      <SectionNav label="Inventory sections" tabs={TABS} />
      {children}
    </div>
  );
}
