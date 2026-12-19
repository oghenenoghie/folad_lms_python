"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const TABS = [
  { href: "/accounting/journals", label: "Journals" },
  { href: "/accounting/approvals", label: "Approvals" },
  { href: "/accounting/accounts", label: "Chart of accounts" },
  { href: "/accounting/reports", label: "Reports" },
  { href: "/accounting/periods", label: "Periods" },
];

export function AccountingNav() {
  const path = usePathname();
  return (
    <nav aria-label="Accounting sections" className="flex flex-wrap gap-1 border-b pb-2">
      {TABS.map((t) => {
        const active = path === t.href || path.startsWith(`${t.href}/`);
        return (
          <Link
            key={t.href}
            href={t.href}
            aria-current={active ? "page" : undefined}
            className={
              active
                ? "rounded-md bg-accent px-3 py-1.5 text-sm font-medium"
                : "rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:bg-accent/50"
            }
          >
            {t.label}
          </Link>
        );
      })}
    </nav>
  );
}
