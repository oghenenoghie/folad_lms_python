/** Money is held as integer minor units (kobo). Never use floats for it:
 * conversion from user input is done on the decimal string. */
export function formatMoney(minor: number | null | undefined, currency = "NGN"): string {
  if (minor === null || minor === undefined) return "—";
  const negative = minor < 0;
  const abs = Math.abs(minor);
  const major = Math.floor(abs / 100);
  const cents = String(abs % 100).padStart(2, "0");
  const prefix = currency === "NGN" ? "₦" : `${currency} `;
  const grouped = String(major).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `${negative ? "-" : ""}${prefix}${grouped}.${cents}`;
}

/** "1,234.5" -> 123450. Returns null when the text is not a valid amount. */
export function parseMinor(text: string): number | null {
  const clean = text.replace(/,/g, "").trim();
  if (clean === "") return 0;
  if (!/^\d{1,13}(\.\d{1,2})?$/.test(clean)) return null;
  const [whole, frac = ""] = clean.split(".");
  return Number(whole) * 100 + Number(frac.padEnd(2, "0"));
}

export const SOURCE_LABELS: Record<string, string> = {
  manual: "Manual",
  opening_balance: "Opening balance",
  fee_invoice: "Fee invoice",
  fee_payment: "Fee payment",
  fee_refund: "Fee refund",
  year_end_close: "Year-end close",
  reversal: "Reversal",
};

export const TYPE_LABELS: Record<string, string> = {
  asset: "Asset",
  liability: "Liability",
  equity: "Equity",
  revenue: "Revenue",
  expense: "Expense",
};

export function todayISO(): string {
  return new Date().toISOString().slice(0, 10);
}

export function yearStartISO(): string {
  return `${new Date().getUTCFullYear()}-01-01`;
}

export function formatDate(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  if (!y || !m || !d) return iso;
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

/** 123450 -> "1234.50", for filling an edit form. Integer maths only. */
export function minorToInput(minor: number): string {
  const abs = Math.abs(minor);
  return `${minor < 0 ? "-" : ""}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}
