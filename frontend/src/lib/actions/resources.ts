"use server";

import { revalidatePath } from "next/cache";
import { authorizedDjangoFetch } from "@/lib/session";
import { toActionResult, type ActionResult } from "@/lib/action-result";
import { parseMinor } from "@/lib/accounting/format";
import { RESOURCES, type Field, type ResourceKey, type ResourceSpec } from "@/lib/resources/specs";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const fail = (message: string) => ({ success: false, message, errors: null, data: null }) as ActionResult;

type Values = Record<string, string | boolean>;

function convert(f: Field, raw: string | boolean | undefined): { skip: true } | { value: unknown } | { error: string } {
  if (f.kind === "bool") return { value: raw === true || raw === "true" };
  const s = typeof raw === "string" ? raw.trim() : "";
  if (s === "") return f.required ? { error: `${f.label} is required.` } : { skip: true };
  switch (f.kind) {
    case "text":
    case "textarea":
    case "email":
      if (s.length > 500) return { error: `${f.label} is too long.` };
      if (f.kind === "email" && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(s)) return { error: "Enter a valid email address." };
      return { value: s };
    case "int":
      return /^-?\d{1,9}$/.test(s) ? { value: Number(s) } : { error: `${f.label} must be a whole number.` };
    case "money": {
      const m = parseMinor(s);
      return m === null ? { error: `${f.label} must be an amount with at most two decimals.` } : { value: m };
    }
    case "percent":
      return /^\d{1,3}(\.\d{1,2})?$/.test(s) && Number(s) <= 100 ? { value: s } : { error: `${f.label} must be between 0 and 100.` };
    case "date":
      return /^\d{4}-\d{2}-\d{2}$/.test(s) ? { value: s } : { error: `${f.label} must be a date.` };
    case "select":
      return f.options?.some((o) => o.value === s) ? { value: s } : { error: `Choose a valid ${f.label.toLowerCase()}.` };
    case "ref":
      return UUID.test(s) ? { value: s } : { error: `Choose a ${f.label.toLowerCase()}.` };
  }
}

export async function saveResource(key: ResourceKey, id: string | null, values: Values, presets: Record<string, string> = {}): Promise<ActionResult> {
  const spec: ResourceSpec | undefined = RESOURCES[key];
  if (!spec) return fail("Unknown request.");
  if (id !== null && !UUID.test(id)) return fail("Invalid request.");
  const body: Record<string, unknown> = {};
  for (const f of spec.fields) {
    if (id !== null && f.createOnly) continue;
    const raw = f.name in presets ? presets[f.name] : values[f.name];
    const r = convert(f, raw);
    if ("error" in r) return fail(r.error);
    if ("value" in r) body[f.api ?? f.name] = r.value;
  }
  if (key === "stock_movement") {
    const q = Number(body.quantity);
    if (q === 0) return fail("Quantity cannot be zero.");
    if (body.movement_type === "in") body.quantity = Math.abs(q);
    if (body.movement_type === "out") body.quantity = -Math.abs(q);
  }
  if (key === "discount") {
    if (body.discount_type === "percentage" && body.percentage === undefined) return fail("Enter a percentage.");
    if (body.discount_type === "fixed_amount" && body.fixed_amount_minor === undefined) return fail("Enter a fixed amount.");
  }
  const res = await authorizedDjangoFetch(id ? `${spec.path}/${id}` : spec.path, {
    method: id ? "PATCH" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const result = await toActionResult(res);
  if (result.success) for (const p of spec.revalidate) revalidatePath(p, "layout");
  return result;
}

export async function deleteResource(key: ResourceKey, id: string): Promise<ActionResult> {
  const spec: ResourceSpec | undefined = RESOURCES[key];
  if (!spec || !("deletable" in spec) || !spec.deletable || !UUID.test(id)) return fail("Unknown request.");
  const res = await authorizedDjangoFetch(`${spec.path}/${id}`, { method: "DELETE" });
  if (res.status === 204) {
    for (const p of spec.revalidate) revalidatePath(p, "layout");
    return { success: true, message: null, errors: null, data: null };
  }
  return toActionResult(res);
}

const ACTION_PATHS = {
  invoice_issue: { path: (id: string) => `/api/v1/invoices/${id}/issue`, revalidate: "/finance" },
  invoice_cancel: { path: (id: string) => `/api/v1/invoices/${id}/cancel`, revalidate: "/finance" },
  po_order: { path: (id: string) => `/api/v1/purchase-orders/${id}/mark-ordered`, revalidate: "/inventory" },
  po_receive: { path: (id: string) => `/api/v1/purchase-orders/${id}/receive`, revalidate: "/inventory" },
  po_cancel: { path: (id: string) => `/api/v1/purchase-orders/${id}/cancel`, revalidate: "/inventory" },
} as const;

export async function runAction(action: keyof typeof ACTION_PATHS, id: string): Promise<ActionResult> {
  const a = ACTION_PATHS[action];
  if (!a || !UUID.test(id)) return fail("Unknown request.");
  const res = await authorizedDjangoFetch(a.path(id), { method: "POST" });
  const result = await toActionResult(res);
  if (result.success) revalidatePath(a.revalidate, "layout");
  return result;
}
