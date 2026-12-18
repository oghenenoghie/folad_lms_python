"use client";

import { useState, useTransition, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import type { ActionResult } from "@/lib/action-result";

export function ActionButton({
  action,
  children,
  success,
  variant = "secondary",
  size = "sm",
}: {
  action: () => Promise<ActionResult>;
  children: ReactNode;
  success: string;
  variant?: "default" | "secondary" | "outline" | "destructive";
  size?: "sm" | "default";
}) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const [, setErr] = useState<string | null>(null);
  return (
    <Button
      variant={variant}
      size={size}
      disabled={pending}
      onClick={() =>
        start(async () => {
          const r = await action();
          if (r.success) {
            toast.success(success);
            router.refresh();
          } else {
            setErr(r.message);
            toast.error(r.message ?? "That did not work. Try again.");
          }
        })
      }
    >
      {pending && <Loader2 className="h-4 w-4 animate-spin" />}
      {children}
    </Button>
  );
}
