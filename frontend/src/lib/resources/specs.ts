/** Shared by the form dialog (client) and the server action. The server
 * action re-validates everything from these specs, so the client check is a
 * convenience only and the specs are the single allow-list of writable
 * fields. */
export type FieldKind = "text" | "textarea" | "email" | "int" | "money" | "percent" | "date" | "bool" | "select" | "ref";

export type Field = {
  name: string;
  /** API key when it differs from the form name (money fields send minor units). */
  api?: string;
  label: string;
  kind: FieldKind;
  required?: boolean;
  createOnly?: boolean;
  options?: { value: string; label: string }[];
  hint?: string;
};

export type ResourceSpec = {
  path: string;
  noun: string;
  fields: Field[];
  deletable?: boolean;
  revalidate: string[];
};

const money = (name: string, label: string, api: string, required = true): Field => ({ name, label, kind: "money", api, required });

export const RESOURCES = {
  supplier: {
    path: "/api/v1/suppliers",
    noun: "supplier",
    deletable: true,
    revalidate: ["/inventory"],
    fields: [
      { name: "school", label: "School", kind: "ref", required: true, createOnly: true },
      { name: "name", label: "Name", kind: "text", required: true },
      { name: "contact_email", label: "Email", kind: "email" },
      { name: "contact_phone", label: "Phone", kind: "text" },
      { name: "address", label: "Address", kind: "textarea" },
    ],
  },
  item: {
    path: "/api/v1/inventory-items",
    noun: "item",
    deletable: true,
    revalidate: ["/inventory"],
    fields: [
      { name: "school", label: "School", kind: "ref", required: true, createOnly: true },
      { name: "name", label: "Name", kind: "text", required: true },
      { name: "sku", label: "SKU", kind: "text", required: true },
      { name: "category", label: "Category", kind: "text" },
      { name: "reorder_level", label: "Reorder level", kind: "int", hint: "Flag the item when stock falls to this number or below." },
    ],
  },
  purchase_order: {
    path: "/api/v1/purchase-orders",
    noun: "purchase order",
    deletable: true,
    revalidate: ["/inventory"],
    fields: [
      { name: "supplier", label: "Supplier", kind: "ref", required: true, createOnly: true },
      { name: "item", label: "Item", kind: "ref", required: true, createOnly: true },
      { name: "quantity_ordered", label: "Quantity", kind: "int", required: true },
      money("unit_cost", "Unit cost", "unit_cost_minor"),
    ],
  },
  stock_movement: {
    path: "/api/v1/stock-movements",
    noun: "stock movement",
    revalidate: ["/inventory"],
    fields: [
      { name: "item", label: "Item", kind: "ref", required: true },
      {
        name: "movement_type",
        label: "Type",
        kind: "select",
        required: true,
        options: [
          { value: "in", label: "Stock in" },
          { value: "out", label: "Stock out" },
          { value: "adjustment", label: "Adjustment (use a minus sign to reduce)" },
        ],
      },
      { name: "quantity", label: "Quantity", kind: "int", required: true },
      { name: "note", label: "Note", kind: "text" },
    ],
  },
  fee_structure: {
    path: "/api/v1/fee-structures",
    noun: "fee structure",
    deletable: true,
    revalidate: ["/finance"],
    fields: [
      { name: "term", label: "Term", kind: "ref", required: true, createOnly: true },
      { name: "name", label: "Name", kind: "text", required: true },
      { name: "is_active", label: "Active", kind: "bool" },
    ],
  },
  fee_item: {
    path: "/api/v1/fee-items",
    noun: "fee item",
    deletable: true,
    revalidate: ["/finance"],
    fields: [
      { name: "fee_structure", label: "Fee structure", kind: "ref", required: true, createOnly: true },
      { name: "name", label: "Name", kind: "text", required: true },
      money("amount", "Amount", "amount_minor"),
      { name: "is_mandatory", label: "Mandatory", kind: "bool" },
    ],
  },
  discount: {
    path: "/api/v1/discounts",
    noun: "discount",
    deletable: true,
    revalidate: ["/finance"],
    fields: [
      { name: "school", label: "School", kind: "ref", required: true, createOnly: true },
      { name: "name", label: "Name", kind: "text", required: true },
      {
        name: "discount_type",
        label: "Type",
        kind: "select",
        required: true,
        options: [
          { value: "percentage", label: "Percentage" },
          { value: "fixed_amount", label: "Fixed amount" },
        ],
      },
      { name: "percentage", label: "Percentage", kind: "percent", hint: "For percentage discounts, 0 to 100." },
      money("fixed_amount", "Fixed amount", "fixed_amount_minor", false),
      { name: "is_active", label: "Active", kind: "bool" },
    ],
  },
  scholarship: {
    path: "/api/v1/scholarships",
    noun: "scholarship",
    deletable: true,
    revalidate: ["/finance"],
    fields: [
      { name: "student", label: "Student", kind: "ref", required: true, createOnly: true },
      { name: "discount", label: "Discount", kind: "ref", required: true },
      { name: "academic_year", label: "Academic year", kind: "ref", required: true, createOnly: true },
      { name: "is_active", label: "Active", kind: "bool" },
    ],
  },
  invoice: {
    path: "/api/v1/invoices",
    noun: "invoice",
    deletable: true,
    revalidate: ["/finance"],
    fields: [
      { name: "student", label: "Student", kind: "ref", required: true, createOnly: true },
      { name: "term", label: "Term", kind: "ref", required: true, createOnly: true },
      { name: "due_date", label: "Due date", kind: "date" },
    ],
  },
  invoice_line: {
    path: "/api/v1/invoice-lines",
    noun: "invoice line",
    deletable: true,
    revalidate: ["/finance"],
    fields: [
      { name: "invoice", label: "Invoice", kind: "ref", required: true, createOnly: true },
      { name: "fee_item", label: "Fee item", kind: "ref", hint: "Pick a fee item, or leave empty and type a description and amount." },
      { name: "description", label: "Description", kind: "text" },
      { name: "quantity", label: "Quantity", kind: "int" },
      money("unit_amount", "Unit amount", "unit_amount_minor", false),
      { name: "discount", label: "Discount", kind: "ref" },
    ],
  },
  payment: {
    path: "/api/v1/payments",
    noun: "payment",
    revalidate: ["/finance"],
    fields: [
      { name: "invoice", label: "Invoice", kind: "ref", required: true, createOnly: true },
      { name: "reference", label: "Reference", kind: "text", required: true, hint: "Bank slip, transfer or cheque number. Must be unique." },
      money("amount", "Amount", "amount_minor"),
      {
        name: "method",
        label: "Method",
        kind: "select",
        required: true,
        options: [
          { value: "cash", label: "Cash" },
          { value: "bank_transfer", label: "Bank transfer" },
          { value: "card", label: "Card" },
          { value: "ussd", label: "USSD" },
          { value: "cheque", label: "Cheque" },
        ],
      },
    ],
  },
  refund: {
    path: "/api/v1/refunds",
    noun: "refund",
    revalidate: ["/finance"],
    fields: [
      { name: "payment", label: "Payment", kind: "ref", required: true, createOnly: true },
      money("amount", "Amount", "amount_minor"),
      { name: "reason", label: "Reason", kind: "textarea", required: true },
    ],
  },
} as const satisfies Record<string, ResourceSpec>;

export type ResourceKey = keyof typeof RESOURCES;
