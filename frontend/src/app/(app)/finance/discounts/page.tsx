import type { Metadata } from "next";
import { Plus } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { NoAccess } from "@/components/empty-state";
import { DeleteButton, ResourceDialog } from "@/components/resources/resource-dialog";
import { formatMoney, minorToInput } from "@/lib/accounting/format";
import { byId, getList, getLookups, studentName } from "@/lib/ops/server";
import type { Discount, Scholarship } from "@/lib/ops/types";

export const metadata: Metadata = { title: "Discounts and scholarships" };

export default async function DiscountsPage() {
  const [discounts, scholarships, lk] = await Promise.all([
    getList<Discount>("/api/v1/discounts"),
    getList<Scholarship>("/api/v1/scholarships"),
    getLookups(),
  ]);
  const dmap = byId(discounts);
  const years = new Map(lk.yearRefs.map((y) => [y.value, y.label]));
  const discountRefs = (discounts ?? []).map((d) => ({ value: d.public_id, label: d.name }));
  const add = (t: string) => (
    <>
      <Plus className="h-4 w-4" /> {t}
    </>
  );
  return (
    <div className="space-y-10">
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-medium">Discounts</h2>
          <ResourceDialog resource="discount" title="New discount" refs={{ school: lk.schoolRefs }} initial={{ is_active: true, discount_type: "percentage" }} variant="default" trigger={add("New discount")} />
        </div>
        {discounts === null ? (
          <NoAccess what="discounts" />
        ) : discounts.length === 0 ? (
          <p className="rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">No discounts yet.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Name</TableHead>
                <TableHead>Value</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="w-36" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {discounts.map((d) => (
                <TableRow key={d.public_id}>
                  <TableCell>{d.name}</TableCell>
                  <TableCell className="tabular-nums">{d.discount_type === "percentage" ? `${d.percentage}%` : formatMoney(d.fixed_amount_minor ?? 0, "NGN")}</TableCell>
                  <TableCell>
                    <Badge variant={d.is_active ? "outline" : "secondary"}>{d.is_active ? "Active" : "Inactive"}</Badge>
                  </TableCell>
                  <TableCell className="text-right">
                    <ResourceDialog
                      resource="discount"
                      id={d.public_id}
                      title={`Edit ${d.name}`}
                      initial={{
                        name: d.name,
                        discount_type: d.discount_type,
                        percentage: d.percentage ?? "",
                        fixed_amount: d.fixed_amount_minor != null ? minorToInput(d.fixed_amount_minor) : "",
                        is_active: d.is_active,
                      }}
                      trigger="Edit"
                      variant="ghost"
                    />
                    <DeleteButton resource="discount" id={d.public_id} label={d.name} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-medium">Scholarships</h2>
          <ResourceDialog
            resource="scholarship"
            title="New scholarship"
            refs={{ student: lk.studentRefs, discount: discountRefs, academic_year: lk.yearRefs }}
            initial={{ is_active: true }}
            variant="default"
            trigger={add("New scholarship")}
          />
        </div>
        {scholarships === null ? (
          <NoAccess what="scholarships" />
        ) : scholarships.length === 0 ? (
          <p className="rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">No scholarships yet.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Student</TableHead>
                <TableHead>Discount</TableHead>
                <TableHead>Year</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="w-36" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {scholarships.map((s) => (
                <TableRow key={s.public_id}>
                  <TableCell>{studentName(lk.students.get(s.student))}</TableCell>
                  <TableCell>{dmap.get(s.discount)?.name ?? "—"}</TableCell>
                  <TableCell>{years.get(s.academic_year) ?? "—"}</TableCell>
                  <TableCell>
                    <Badge variant={s.is_active ? "outline" : "secondary"}>{s.is_active ? "Active" : "Inactive"}</Badge>
                  </TableCell>
                  <TableCell className="text-right">
                    <ResourceDialog
                      resource="scholarship"
                      id={s.public_id}
                      title="Edit scholarship"
                      refs={{ discount: discountRefs }}
                      initial={{ discount: s.discount, is_active: s.is_active }}
                      trigger="Edit"
                      variant="ghost"
                    />
                    <DeleteButton resource="scholarship" id={s.public_id} label="this scholarship" />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </section>
    </div>
  );
}
