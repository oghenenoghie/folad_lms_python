import type { Metadata } from "next";
import { Plus, ShoppingCart } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ActionButton } from "@/components/cbt/action-button";
import { EmptyState, NoAccess } from "@/components/empty-state";
import { DeleteButton, ResourceDialog } from "@/components/resources/resource-dialog";
import { formatMoney, minorToInput } from "@/lib/accounting/format";
import { byId, getList } from "@/lib/ops/server";
import { runAction } from "@/lib/actions/resources";
import { PO_STATUS } from "@/lib/ops/labels";
import type { InventoryItem, PurchaseOrder, Supplier } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Purchase orders" };

export default async function OrdersPage() {
  const [orders, items, suppliers] = await Promise.all([
    getList<PurchaseOrder>("/api/v1/purchase-orders"),
    getList<InventoryItem>("/api/v1/inventory-items"),
    getList<Supplier>("/api/v1/suppliers"),
  ]);
  const im = byId(items);
  const sm = byId(suppliers);
  const refs = {
    item: (items ?? []).map((i) => ({ value: i.public_id, label: `${i.name} (${i.sku})` })),
    supplier: (suppliers ?? []).map((s) => ({ value: s.public_id, label: s.name })),
  };
  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <ResourceDialog
          resource="purchase_order"
          title="New purchase order"
          description="One item per order. The order starts as a draft."
          refs={refs}
          variant="default"
          trigger={
            <>
              <Plus className="h-4 w-4" /> New order
            </>
          }
        />
      </div>
      {orders === null ? (
        <NoAccess what="purchase orders" />
      ) : orders.length === 0 ? (
        <EmptyState icon={ShoppingCart} title="No purchase orders" body="Create an order, mark it ordered, then receive it to add stock." />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Order</TableHead>
              <TableHead>Item</TableHead>
              <TableHead>Supplier</TableHead>
              <TableHead className="text-right">Qty</TableHead>
              <TableHead className="text-right">Unit cost</TableHead>
              <TableHead className="text-right">Total</TableHead>
              <TableHead>Status</TableHead>
              <TableHead />
            </TableRow>
          </TableHeader>
          <TableBody>
            {orders.map((o) => (
              <TableRow key={o.public_id}>
                <TableCell className="font-medium">{o.order_number}</TableCell>
                <TableCell>{im.get(o.item)?.name ?? "—"}</TableCell>
                <TableCell>{sm.get(o.supplier)?.name ?? "—"}</TableCell>
                <TableCell className="text-right tabular-nums">{o.quantity_ordered}</TableCell>
                <TableCell className="text-right tabular-nums">{formatMoney(o.unit_cost_minor, o.currency_code)}</TableCell>
                <TableCell className="text-right tabular-nums">{formatMoney(o.unit_cost_minor * o.quantity_ordered, o.currency_code)}</TableCell>
                <TableCell>
                  <Badge variant={o.status === "received" ? "default" : "outline"}>{PO_STATUS[o.status]}</Badge>
                </TableCell>
                <TableCell>
                  <div className="flex justify-end gap-1">
                    {o.status === "draft" && (
                      <>
                        <ActionButton
                          variant="outline"
                          success="Marked as ordered"
                          action={async () => {
                            "use server";
                            return runAction("po_order", o.public_id);
                          }}
                        >
                          Mark ordered
                        </ActionButton>
                        <ResourceDialog
                          resource="purchase_order"
                          id={o.public_id}
                          title={`Edit ${o.order_number}`}
                          initial={{ quantity_ordered: String(o.quantity_ordered), unit_cost: minorToInput(o.unit_cost_minor) }}
                          trigger="Edit"
                          variant="ghost"
                        />
                        <DeleteButton resource="purchase_order" id={o.public_id} label={o.order_number} />
                      </>
                    )}
                    {o.status === "ordered" && (
                      <ActionButton
                        variant="default"
                        success="Received. Stock updated"
                        action={async () => {
                          "use server";
                          return runAction("po_receive", o.public_id);
                        }}
                      >
                        Receive
                      </ActionButton>
                    )}
                    {(o.status === "draft" || o.status === "ordered") && (
                      <ActionButton
                        variant="secondary"
                        success="Order cancelled"
                        action={async () => {
                          "use server";
                          return runAction("po_cancel", o.public_id);
                        }}
                      >
                        Cancel
                      </ActionButton>
                    )}
                  </div>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
