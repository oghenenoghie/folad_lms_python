import type { Metadata } from "next";
import { Package, Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, NoAccess } from "@/components/empty-state";
import { DeleteButton, ResourceDialog } from "@/components/resources/resource-dialog";
import { getList, getLookups } from "@/lib/ops/server";
import type { InventoryItem } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Inventory items" };

export default async function ItemsPage() {
  const [items, lk] = await Promise.all([getList<InventoryItem>("/api/v1/inventory-items"), getLookups()]);
  return (
    <div className="space-y-4">
      <div className="flex justify-end gap-2">
        <ResourceDialog
          resource="stock_movement"
          title="Record stock movement"
          description="Use adjustment for counts and corrections. A movement cannot be edited, only corrected by another."
          refs={{ item: (items ?? []).map((i) => ({ value: i.public_id, label: `${i.name} (${i.sku})` })) }}
          initial={{ movement_type: "adjustment" }}
          trigger="Record movement"
        />
        <ResourceDialog
          resource="item"
          title="New inventory item"
          refs={{ school: lk.schoolRefs }}
          initial={{ reorder_level: "0" }}
          variant="default"
          trigger={
            <>
              <Plus className="h-4 w-4" /> New item
            </>
          }
        />
      </div>
      {items === null ? (
        <NoAccess what="inventory" />
      ) : items.length === 0 ? (
        <EmptyState icon={Package} title="No items" body="Add the goods the school buys and stocks." />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Item</TableHead>
              <TableHead>SKU</TableHead>
              <TableHead>Category</TableHead>
              <TableHead className="text-right">On hand</TableHead>
              <TableHead className="text-right">Reorder at</TableHead>
              <TableHead className="w-36" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {items.map((i) => (
              <TableRow key={i.public_id}>
                <TableCell className="font-medium">
                  {i.name} {i.quantity_on_hand <= i.reorder_level && <Badge variant="destructive">Low stock</Badge>}
                </TableCell>
                <TableCell>{i.sku}</TableCell>
                <TableCell>{i.category || "—"}</TableCell>
                <TableCell className="text-right tabular-nums">{i.quantity_on_hand}</TableCell>
                <TableCell className="text-right tabular-nums">{i.reorder_level}</TableCell>
                <TableCell className="text-right">
                  <ResourceDialog
                    resource="item"
                    id={i.public_id}
                    title={`Edit ${i.name}`}
                    initial={{ name: i.name, sku: i.sku, category: i.category, reorder_level: String(i.reorder_level) }}
                    trigger="Edit"
                    variant="ghost"
                  />
                  <DeleteButton resource="item" id={i.public_id} label={i.name} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
