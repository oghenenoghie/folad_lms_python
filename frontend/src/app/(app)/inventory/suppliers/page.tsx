import type { Metadata } from "next";
import { Plus, Truck } from "lucide-react";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, NoAccess } from "@/components/empty-state";
import { DeleteButton, ResourceDialog } from "@/components/resources/resource-dialog";
import { getList, getLookups } from "@/lib/ops/server";
import type { Supplier } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Suppliers" };

export default async function SuppliersPage() {
  const [suppliers, lk] = await Promise.all([getList<Supplier>("/api/v1/suppliers"), getLookups()]);
  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <ResourceDialog
          resource="supplier"
          title="New supplier"
          refs={{ school: lk.schoolRefs }}
          variant="default"
          trigger={
            <>
              <Plus className="h-4 w-4" /> New supplier
            </>
          }
        />
      </div>
      {suppliers === null ? (
        <NoAccess what="suppliers" />
      ) : suppliers.length === 0 ? (
        <EmptyState icon={Truck} title="No suppliers" body="Add the vendors you buy from." />
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Email</TableHead>
              <TableHead>Phone</TableHead>
              <TableHead>Address</TableHead>
              <TableHead className="w-36" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {suppliers.map((s) => (
              <TableRow key={s.public_id}>
                <TableCell className="font-medium">{s.name}</TableCell>
                <TableCell>{s.contact_email || "—"}</TableCell>
                <TableCell>{s.contact_phone || "—"}</TableCell>
                <TableCell className="max-w-xs truncate">{s.address || "—"}</TableCell>
                <TableCell className="text-right">
                  <ResourceDialog
                    resource="supplier"
                    id={s.public_id}
                    title={`Edit ${s.name}`}
                    initial={{ name: s.name, contact_email: s.contact_email, contact_phone: s.contact_phone, address: s.address }}
                    trigger="Edit"
                    variant="ghost"
                  />
                  <DeleteButton resource="supplier" id={s.public_id} label={s.name} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
