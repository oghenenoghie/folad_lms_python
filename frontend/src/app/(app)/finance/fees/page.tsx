import type { Metadata } from "next";
import { Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { NoAccess } from "@/components/empty-state";
import { DeleteButton, ResourceDialog } from "@/components/resources/resource-dialog";
import { formatMoney, minorToInput } from "@/lib/accounting/format";
import { getList, getLookups } from "@/lib/ops/server";
import type { FeeItem, FeeStructure } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Fee structures" };

export default async function FeesPage() {
  const [structures, items, lk] = await Promise.all([
    getList<FeeStructure>("/api/v1/fee-structures"),
    getList<FeeItem>("/api/v1/fee-items"),
    getLookups(),
  ]);
  if (structures === null) return <NoAccess what="fee structures" />;
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <p className="text-sm text-muted-foreground">A fee structure lists what a term costs. Its items become invoice lines.</p>
        <ResourceDialog
          resource="fee_structure"
          title="New fee structure"
          refs={{ term: lk.termRefs }}
          initial={{ is_active: true }}
          variant="default"
          trigger={
            <>
              <Plus className="h-4 w-4" /> New structure
            </>
          }
        />
      </div>
      {structures.length === 0 && <p className="rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">No fee structures yet.</p>}
      {structures.map((s) => {
        const mine = (items ?? []).filter((i) => i.fee_structure === s.public_id);
        const term = lk.terms.get(s.term);
        return (
          <section key={s.public_id} className="space-y-2 rounded-lg border p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-medium">
                {s.name} <span className="text-sm font-normal text-muted-foreground">{term ? lk.termLabel(term) : ""}</span>{" "}
                {!s.is_active && <Badge variant="secondary">Inactive</Badge>}
              </h2>
              <div className="flex gap-1">
                <ResourceDialog
                  resource="fee_item"
                  title={`Add fee item to ${s.name}`}
                  presets={{ fee_structure: s.public_id }}
                  initial={{ is_mandatory: true }}
                  trigger="Add item"
                />
                <ResourceDialog resource="fee_structure" id={s.public_id} title="Edit fee structure" initial={{ name: s.name, is_active: s.is_active }} trigger="Edit" variant="ghost" />
                <DeleteButton resource="fee_structure" id={s.public_id} label={s.name} />
              </div>
            </div>
            {mine.length === 0 ? (
              <p className="text-sm text-muted-foreground">No fee items.</p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Item</TableHead>
                    <TableHead>Mandatory</TableHead>
                    <TableHead className="text-right">Amount</TableHead>
                    <TableHead className="w-36" />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {mine.map((i) => (
                    <TableRow key={i.public_id}>
                      <TableCell>{i.name}</TableCell>
                      <TableCell>{i.is_mandatory ? "Yes" : "No"}</TableCell>
                      <TableCell className="text-right tabular-nums">{formatMoney(i.amount_minor, i.currency_code)}</TableCell>
                      <TableCell className="text-right">
                        <ResourceDialog
                          resource="fee_item"
                          id={i.public_id}
                          title={`Edit ${i.name}`}
                          initial={{ name: i.name, amount: minorToInput(i.amount_minor), is_mandatory: i.is_mandatory }}
                          trigger="Edit"
                          variant="ghost"
                        />
                        <DeleteButton resource="fee_item" id={i.public_id} label={i.name} />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </section>
        );
      })}
    </div>
  );
}
