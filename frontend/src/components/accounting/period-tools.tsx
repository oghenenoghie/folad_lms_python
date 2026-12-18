"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { closeFiscalYear, generatePeriods } from "@/lib/actions/accounting";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export function GeneratePeriods({ defaultYear }: { defaultYear: number }) {
  const router = useRouter();
  const [year, setYear] = useState(String(defaultYear));
  const [month, setMonth] = useState("1");
  const [pending, start] = useTransition();
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        start(async () => {
          const r = await generatePeriods(Number(year), Number(month));
          if (r.success) {
            toast.success("Periods created");
            router.refresh();
          } else toast.error(r.message ?? "That did not work. Try again.");
        });
      }}
    >
      <div className="space-y-1">
        <Label htmlFor="gp-year">Fiscal year</Label>
        <Input id="gp-year" inputMode="numeric" className="w-28" value={year} onChange={(e) => setYear(e.target.value)} />
      </div>
      <div className="space-y-1">
        <Label htmlFor="gp-month">Starts in</Label>
        <select id="gp-month" className="h-9 rounded-md border bg-background px-2" value={month} onChange={(e) => setMonth(e.target.value)}>
          {MONTHS.map((m, i) => (
            <option key={m} value={i + 1}>
              {m}
            </option>
          ))}
        </select>
      </div>
      <Button type="submit" variant="outline" disabled={pending}>
        {pending && <Loader2 className="h-4 w-4 animate-spin" />}
        Create periods
      </Button>
    </form>
  );
}

export function CloseYear({ years }: { years: number[] }) {
  const router = useRouter();
  const [year, setYear] = useState(String(years[years.length - 1] ?? ""));
  const [pending, start] = useTransition();
  if (years.length === 0) return null;
  return (
    <div className="flex flex-wrap items-end gap-3">
      <div className="space-y-1">
        <Label htmlFor="cy-year">Fiscal year</Label>
        <select id="cy-year" className="h-9 rounded-md border bg-background px-2" value={year} onChange={(e) => setYear(e.target.value)}>
          {years.map((y) => (
            <option key={y} value={y}>
              {y}
            </option>
          ))}
        </select>
      </div>
      <AlertDialog>
        <AlertDialogTrigger asChild>
          <Button variant="outline">Close fiscal year</Button>
        </AlertDialogTrigger>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Close fiscal year {year}?</AlertDialogTitle>
            <AlertDialogDescription>
              This posts a closing journal that moves every revenue and expense balance into retained earnings. It can be done once per
              year, and the last period must still be open. To undo it you must reverse the closing journal by hand.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              disabled={pending}
              onClick={() =>
                start(async () => {
                  const r = await closeFiscalYear(Number(year));
                  if (r.success) {
                    toast.success(`Fiscal year ${year} closed`);
                    router.refresh();
                  } else toast.error(r.message ?? "That did not work. Try again.");
                })
              }
            >
              Close year
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
