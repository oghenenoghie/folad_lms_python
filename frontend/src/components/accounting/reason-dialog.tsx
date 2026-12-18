"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import type { ActionResult } from "@/lib/action-result";

/** One dialog for every "give a reason" action (reject, reverse, reopen).
 * The reason is required here and checked again on the server and API. */
export function ReasonDialog({
  trigger,
  title,
  description,
  confirmLabel,
  withDate,
  defaultDate,
  success,
  action,
  destructive = false,
}: {
  trigger: string;
  title: string;
  description: string;
  confirmLabel: string;
  withDate?: boolean;
  defaultDate?: string;
  success: string;
  action: (reason: string, date: string) => Promise<ActionResult>;
  destructive?: boolean;
}) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [date, setDate] = useState(defaultDate ?? "");
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const valid = reason.trim().length >= 5 && (!withDate || date !== "");

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size="sm" variant="outline">
          {trigger}
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description}</DialogDescription>
        </DialogHeader>
        <div className="space-y-4">
          {withDate && (
            <div className="space-y-2">
              <Label htmlFor="rd-date">Date</Label>
              <Input id="rd-date" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
            </div>
          )}
          <div className="space-y-2">
            <Label htmlFor="rd-reason">Reason</Label>
            <Textarea
              id="rd-reason"
              value={reason}
              maxLength={500}
              onChange={(e) => setReason(e.target.value)}
              aria-describedby="rd-hint"
            />
            <p id="rd-hint" className="text-xs text-muted-foreground">
              At least 5 characters. This is kept on the record.
            </p>
          </div>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button
            variant={destructive ? "destructive" : "default"}
            disabled={!valid || pending}
            onClick={() =>
              start(async () => {
                setError(null);
                const r = await action(reason, date);
                if (r.success) {
                  toast.success(success);
                  setOpen(false);
                  setReason("");
                  router.refresh();
                } else {
                  setError(r.message ?? "That did not work. Try again.");
                }
              })
            }
          >
            {pending && <Loader2 className="h-4 w-4 animate-spin" />}
            {confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
