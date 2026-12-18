"use client";

import { useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { gradeAnswer } from "@/lib/actions/cbt";

export function GradeForm({
  answerId,
  examId,
  attemptId,
  max,
  graded,
  current,
}: {
  answerId: string;
  examId: string;
  attemptId: string;
  max: string;
  graded: boolean;
  current: string | null;
}) {
  const router = useRouter();
  const [value, setValue] = useState(current ?? "");
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const id = `grade-${answerId}`;

  if (graded) {
    return (
      <p className="text-sm tabular-nums">
        Marked: <span className="font-medium">{current}</span> / {max}
      </p>
    );
  }

  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        setError(null);
        if (Number(value) > Number(max)) return setError(`The maximum is ${max}.`);
        start(async () => {
          const r = await gradeAnswer(answerId, examId, attemptId, value.trim());
          if (r.success) {
            toast.success("Marks saved");
            router.refresh();
          } else setError(r.message ?? "Could not save marks.");
        });
      }}
    >
      <div className="space-y-1">
        <Label htmlFor={id}>Marks (out of {max})</Label>
        <Input id={id} inputMode="decimal" className="w-28 tabular-nums" value={value} onChange={(e) => setValue(e.target.value)} required />
      </div>
      <Button type="submit" disabled={pending || value.trim() === ""}>
        {pending && <Loader2 className="h-4 w-4 animate-spin" />}
        Save marks
      </Button>
      {error && (
        <p role="alert" className="w-full text-sm text-destructive">
          {error}
        </p>
      )}
      <p className="w-full text-xs text-muted-foreground">Marks cannot be changed once saved.</p>
    </form>
  );
}
