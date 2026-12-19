"use client";

import { useState, useTransition, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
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
import { RESOURCES, type Field, type ResourceKey } from "@/lib/resources/specs";
import { deleteResource, saveResource } from "@/lib/actions/resources";

export type RefOptions = Record<string, { value: string; label: string }[]>;

const selectClass = "h-9 w-full rounded-md border bg-background px-2 text-sm";

/** Create or edit any resource from its spec. `presets` fixes a field to a
 * known id (for example the invoice when adding a line) and hides it. */
export function ResourceDialog({
  resource,
  id = null,
  initial = {},
  refs = {},
  presets = {},
  trigger,
  title,
  description,
  size = "sm",
  variant = "outline",
  submitLabel,
}: {
  resource: ResourceKey;
  id?: string | null;
  initial?: Record<string, string | boolean>;
  refs?: RefOptions;
  presets?: Record<string, string>;
  trigger: ReactNode;
  title: string;
  description?: string;
  size?: "sm" | "default";
  variant?: "outline" | "default" | "ghost" | "secondary";
  submitLabel?: string;
}) {
  const spec = RESOURCES[resource];
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState<Record<string, string | boolean>>(initial);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();

  const fields = (spec.fields as readonly Field[]).filter((f) => !(id && f.createOnly) && !(f.name in presets));
  const set = (name: string, v: string | boolean) => setValues((s) => ({ ...s, [name]: v }));

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        setOpen(o);
        if (o) {
          setValues(initial);
          setError(null);
        }
      }}
    >
      <DialogTrigger asChild>
        <Button size={size} variant={variant}>
          {trigger}
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>{description ?? "Fields marked required must be filled in."}</DialogDescription>
        </DialogHeader>
        <form
          id={`rf-${resource}`}
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            start(async () => {
              setError(null);
              const r = await saveResource(resource, id, values, presets);
              if (r.success) {
                toast.success(id ? `Saved ${spec.noun}` : `Added ${spec.noun}`);
                setOpen(false);
                router.refresh();
              } else setError(r.message ?? "That did not work. Try again.");
            });
          }}
        >
          {fields.map((f) => {
            const fid = `rf-${resource}-${f.name}`;
            const v = values[f.name];
            const opts = f.kind === "select" ? f.options : f.kind === "ref" ? refs[f.name] : undefined;
            return (
              <div key={f.name} className={f.kind === "bool" ? "flex items-center gap-2" : "space-y-2"}>
                {f.kind === "bool" ? (
                  <>
                    <Checkbox id={fid} checked={v === true} onCheckedChange={(c) => set(f.name, c === true)} />
                    <Label htmlFor={fid}>{f.label}</Label>
                  </>
                ) : (
                  <>
                    <Label htmlFor={fid}>
                      {f.label}
                      {f.required ? <span className="text-muted-foreground"> (required)</span> : null}
                    </Label>
                    {opts ? (
                      <select id={fid} className={selectClass} value={(v as string) ?? ""} onChange={(e) => set(f.name, e.target.value)}>
                        <option value="">{f.required ? "Select…" : "None"}</option>
                        {opts.map((o) => (
                          <option key={o.value} value={o.value}>
                            {o.label}
                          </option>
                        ))}
                      </select>
                    ) : f.kind === "textarea" ? (
                      <Textarea id={fid} maxLength={500} value={(v as string) ?? ""} onChange={(e) => set(f.name, e.target.value)} />
                    ) : (
                      <Input
                        id={fid}
                        type={f.kind === "date" ? "date" : f.kind === "email" ? "email" : "text"}
                        inputMode={f.kind === "int" ? "numeric" : f.kind === "money" || f.kind === "percent" ? "decimal" : undefined}
                        className={f.kind === "money" ? "text-right tabular-nums" : undefined}
                        value={(v as string) ?? ""}
                        onChange={(e) => set(f.name, e.target.value)}
                      />
                    )}
                    {f.hint && <p className="text-xs text-muted-foreground">{f.hint}</p>}
                  </>
                )}
              </div>
            );
          })}
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
        </form>
        <DialogFooter>
          <Button variant="outline" type="button" onClick={() => setOpen(false)}>
            Cancel
          </Button>
          <Button type="submit" form={`rf-${resource}`} disabled={pending}>
            {pending && <Loader2 className="h-4 w-4 animate-spin" />}
            {submitLabel ?? (id ? "Save" : "Add")}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function DeleteButton({ resource, id, label }: { resource: ResourceKey; id: string; label: string }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        <Button size="sm" variant="ghost" aria-label={`Delete ${label}`} disabled={pending}>
          Delete
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Delete {label}?</AlertDialogTitle>
          <AlertDialogDescription>This cannot be undone.</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction
            onClick={() =>
              start(async () => {
                const r = await deleteResource(resource, id);
                if (r.success) {
                  toast.success("Deleted");
                  router.refresh();
                } else toast.error(r.message ?? "That did not work. Try again.");
              })
            }
          >
            Delete
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
