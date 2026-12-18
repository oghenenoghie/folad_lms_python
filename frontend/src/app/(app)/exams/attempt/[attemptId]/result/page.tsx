import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getMyAttempt } from "@/lib/cbt/server";
import { formatDateTime } from "@/lib/cbt/format";

export const metadata: Metadata = { title: "Exam result" };

export default async function AttemptResultPage({ params }: { params: Promise<{ attemptId: string }> }) {
  const { attemptId } = await params;
  const detail = await getMyAttempt(attemptId);
  if (!detail) notFound();
  const a = detail.attempt;
  if (a.status === "in_progress") redirect(`/exams/attempt/${attemptId}`);

  const expired = a.status === "expired";

  return (
    <div className="mx-auto max-w-xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-semibold">{expired ? "Time ran out" : "Exam submitted"}</h1>
        <p className="text-sm text-muted-foreground">
          {expired ? "Your answers up to that point were saved and marked." : `Submitted ${formatDateTime(a.submitted_at)}`}
        </p>
      </div>
      <dl className="grid grid-cols-3 gap-4 rounded-lg border p-4">
        <div>
          <dt className="text-sm text-muted-foreground">Score</dt>
          <dd className="text-2xl font-semibold tabular-nums">{a.score}</dd>
        </div>
        <div>
          <dt className="text-sm text-muted-foreground">Percentage</dt>
          <dd className="text-2xl font-semibold tabular-nums">{a.percentage}%</dd>
        </div>
        <div>
          <dt className="text-sm text-muted-foreground">Grade</dt>
          <dd className="text-2xl font-semibold">{a.grade || "—"}</dd>
        </div>
      </dl>
      <p>
        <Badge variant={a.passed ? "default" : "secondary"}>{a.passed ? "Passed" : "Not passed"}</Badge>
      </p>
      <p className="text-sm text-muted-foreground">
        Written answers are marked by a teacher, so this score may rise once they have been marked.
      </p>
      <Button asChild variant="secondary">
        <Link href="/exams">Back to my exams</Link>
      </Button>
    </div>
  );
}
