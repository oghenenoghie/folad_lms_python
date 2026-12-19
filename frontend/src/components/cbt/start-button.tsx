"use client";

import { useState, useTransition } from "react";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { startAttempt } from "@/lib/actions/cbt";

export function StartButton({ candidateId, resume }: { candidateId: string; resume: boolean }) {
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  return (
    <div className="space-y-2">
      <Button
        disabled={pending}
        onClick={() =>
          start(async () => {
            const r = await startAttempt(candidateId);
            if (r?.error) setError(r.error);
          })
        }
      >
        {pending && <Loader2 className="h-4 w-4 animate-spin" />}
        {resume ? "Resume exam" : "Start exam"}
      </Button>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}
