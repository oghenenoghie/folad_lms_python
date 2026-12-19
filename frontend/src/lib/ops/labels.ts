export const INVOICE_STATUS: Record<string, string> = {
  draft: "Draft",
  issued: "Issued",
  partially_paid: "Partly paid",
  paid: "Paid",
  cancelled: "Cancelled",
};
export const PO_STATUS: Record<string, string> = { draft: "Draft", ordered: "Ordered", received: "Received", cancelled: "Cancelled" };
export const METHOD: Record<string, string> = { cash: "Cash", bank_transfer: "Bank transfer", card: "Card", ussd: "USSD", cheque: "Cheque" };
export const MOVEMENT: Record<string, string> = { in: "Stock in", out: "Stock out", adjustment: "Adjustment" };
export const STATUS_WORD: Record<string, string> = {
  pending: "Pending",
  successful: "Successful",
  failed: "Failed",
  completed: "Completed",
  generating: "Generating",
  ready: "Ready",
};
