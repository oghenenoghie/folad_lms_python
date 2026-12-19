import type { Metadata } from "next";
import { ArrowLeftRight } from "lucide-react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, NoAccess } from "@/components/empty-state";
import { formatDate } from "@/lib/accounting/format";
import { byId, getList } from "@/lib/ops/server";
import { MOVEMENT } from "@/lib/ops/labels";
import type { InventoryItem, StockMovement } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Stock movements" };

export default async function MovementsPage() {
  const [rows, items] = await Promise.all([getList<StockMovement>("/api/v1/stock-movements"), getList<InventoryItem>("/api/v1/inventory-items")]);
  const im = byId(items);
  if (rows === null) return <NoAccess what="stock movements" />;
  if (rows.length === 0) return <EmptyState icon={ArrowLeftRight} title="No movements" body="Receiving an order or recording a movement from Items creates entries here." />;
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Date</TableHead>
          <TableHead>Item</TableHead>
          <TableHead>Type</TableHead>
          <TableHead>Note</TableHead>
          <TableHead className="text-right">Quantity</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((m) => (
          <TableRow key={m.public_id}>
            <TableCell className="whitespace-nowrap">{formatDate(m.occurred_at.slice(0, 10))}</TableCell>
            <TableCell>{im.get(m.item)?.name ?? "—"}</TableCell>
            <TableCell>{MOVEMENT[m.movement_type]}</TableCell>
            <TableCell>{m.note || (m.ref_type ? m.ref_type : "—")}</TableCell>
            <TableCell className="text-right tabular-nums">{m.quantity > 0 ? `+${m.quantity}` : m.quantity}</TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
