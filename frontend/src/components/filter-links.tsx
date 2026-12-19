import Link from "next/link";

export function FilterLinks({ base, param, active, options, label }: { base: string; param: string; active: string; options: { value: string; label: string }[]; label: string }) {
  return (
    <nav aria-label={label} className="flex flex-wrap gap-2">
      {options.map((o) => (
        <Link
          key={o.value || "all"}
          href={o.value ? `${base}?${param}=${o.value}` : base}
          aria-current={active === o.value ? "page" : undefined}
          className={
            active === o.value
              ? "rounded-md bg-accent px-3 py-1.5 text-sm font-medium"
              : "rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:bg-accent/50"
          }
        >
          {o.label}
        </Link>
      ))}
    </nav>
  );
}
