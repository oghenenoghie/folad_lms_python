export type Ref = { value: string; label: string };

export type Student = { public_id: string; admission_number: string; first_name: string; last_name: string };
export type Term = { public_id: string; academic_year: string; name: string; is_current: boolean };
export type Year = { public_id: string; school: string; name: string; is_current: boolean };
export type School = { public_id: string; name: string };

export type FeeStructure = { public_id: string; school: string; academic_year: string; term: string; name: string; is_active: boolean };
export type FeeItem = { public_id: string; fee_structure: string; name: string; amount_minor: number; currency_code: string; is_mandatory: boolean };
export type Discount = {
  public_id: string;
  school: string;
  name: string;
  discount_type: "percentage" | "fixed_amount";
  percentage: string | null;
  fixed_amount_minor: number | null;
  is_active: boolean;
};
export type Scholarship = { public_id: string; student: string; discount: string; academic_year: string; is_active: boolean };

export type Invoice = {
  public_id: string;
  school: string;
  student: string;
  academic_year: string;
  term: string;
  invoice_number: string;
  total_minor: number;
  currency_code: string;
  status: "draft" | "issued" | "partially_paid" | "paid" | "cancelled";
  due_date: string | null;
  issued_at: string | null;
  verification_token: string | null;
};
export type InvoiceLine = {
  public_id: string;
  invoice: string;
  fee_item: string | null;
  description: string;
  quantity: number;
  unit_amount_minor: number;
  discount: string | null;
  discount_amount_minor: number;
  amount_minor: number;
};
export type Payment = {
  public_id: string;
  invoice: string;
  reference: string;
  amount_minor: number;
  currency_code: string;
  method: string;
  status: "pending" | "successful" | "failed";
  paid_at: string;
};
export type Refund = {
  public_id: string;
  payment: string;
  amount_minor: number;
  currency_code: string;
  reason: string;
  status: "pending" | "completed" | "failed";
  processed_at: string | null;
};
export type Receipt = {
  public_id: string;
  payment: string;
  receipt_number: string;
  status: "pending" | "generating" | "ready" | "failed";
  file_url: string | null;
  generated_at: string | null;
  error_message: string;
};
export type LedgerEntry = {
  public_id: string;
  school: string;
  account: string;
  debit_minor: number;
  credit_minor: number;
  currency_code: string;
  ref_type: string;
  ref_id: number | null;
  description: string;
  created_at: string;
};

export type InventoryItem = {
  public_id: string;
  school: string;
  name: string;
  sku: string;
  category: string;
  quantity_on_hand: number;
  reorder_level: number;
};
export type Supplier = { public_id: string; school: string; name: string; contact_email: string; contact_phone: string; address: string };
export type PurchaseOrder = {
  public_id: string;
  school: string;
  supplier: string;
  item: string;
  order_number: string;
  quantity_ordered: number;
  unit_cost_minor: number;
  currency_code: string;
  status: "draft" | "ordered" | "received" | "cancelled";
  ordered_at: string | null;
  received_at: string | null;
};
export type StockMovement = {
  public_id: string;
  item: string;
  movement_type: "in" | "out" | "adjustment";
  quantity: number;
  ref_type: string;
  ref_id: number | null;
  note: string;
  occurred_at: string;
};
