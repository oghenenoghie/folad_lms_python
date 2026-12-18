import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { QuestionBody } from "@/components/cbt/question-body";
import { GradeForm } from "@/components/cbt/grade-form";
import { getExamAttemptDetail, getExamQuestions } from "@/lib/cbt/server";
import { QUESTION_TYPE_LABELS, formatDateTime } from "@/lib/cbt/format";

export const metadata: Metadata = { title: "Review attempt" };

const SUSPICIOUS = new Set(["tab_hidden", "fullscreen_exit", "window_blur", "copy_attempt", "paste_attempt", "right_click", "disconnect"]);

export default async function AttemptReviewPage({ params }: { params: Promise<{ examId: string; attemptId: string }> }) {
  const { examId, attemptId } = await params;
  const [detail, examQuestions] = await Promise.all([getExamAttemptDetail(examId, attemptId), getExamQuestions(examId)]);
  if (!detail) notFound();
  const byId = new Map((examQuestions ?? []).map((q) => [q.public_id, q]));
  const { attempt, answers, events } = detail;

  const counts = new Map<string, number>();
  for (const e of events) counts.set(e.event_type, (counts.get(e.event_type) ?? 0) + 1);

  const written = answers.filter((a) => {
    const t = byId.get(a.exam_question)?.snapshot?.question_type;
    return t === "short_answer" || t === "long_answer";
  });
  const waiting = written.filter((a) => !a.graded_at).length;

  return (
    <div className="mx-auto max-w-4xl space-y-8 p-6">
      <div className="space-y-1">
        <Link href={`/cbt/exams/${examId}`} className="text-sm text-muted-foreground underline-offset-4 hover:underline">
          Back to exam
        </Link>
        <h1 className="text-xl font-semibold">Attempt review</h1>
        <p className="text-sm text-muted-foreground tabular-nums">
          Status {attempt.status.replace("_", " ")} · Submitted {formatDateTime(attempt.submitted_at)} · Score {attempt.score} ({attempt.percentage}%)
          {attempt.grade ? ` · Grade ${attempt.grade}` : ""}
        </p>
        <div className="flex flex-wrap gap-2 pt-1">
          {attempt.flagged_for_review && <Badge variant="destructive">Flagged for review</Badge>}
          {waiting > 0 ? <Badge variant="outline">{waiting} written answer{waiting === 1 ? "" : "s"} to mark</Badge> : <Badge variant="secondary">Nothing left to mark</Badge>}
        </div>
      </div>

      <section aria-labelledby="written" className="space-y-4">
        <h2 id="written" className="font-medium">
          Written answers
        </h2>
        {written.length === 0 && <p className="text-sm text-muted-foreground">This attempt has no written answers.</p>}
        {written.map((a) => {
          const q = byId.get(a.exam_question);
          const text = typeof a.response?.text === "string" ? a.response.text : "";
          return (
            <article key={a.public_id} className="space-y-3 rounded-lg border p-4">
              <div className="flex items-center gap-2">
                <Badge variant="secondary">{QUESTION_TYPE_LABELS[q?.snapshot?.question_type ?? ""] ?? "Written"}</Badge>
                <span className="text-sm text-muted-foreground tabular-nums">{q?.effective_marks} marks</span>
              </div>
              {q?.snapshot && <QuestionBody blocks={q.snapshot.blocks} />}
              <div>
                <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">Candidate&apos;s answer</p>
                <p className="mt-1 whitespace-pre-wrap rounded-md bg-muted p-3 text-sm">{text || "No answer given."}</p>
              </div>
              <GradeForm
                answerId={a.public_id}
                examId={examId}
                attemptId={attemptId}
                max={q?.effective_marks ?? "0"}
                graded={a.graded_at !== null}
                current={a.marks_awarded}
              />
            </article>
          );
        })}
      </section>

      <section aria-labelledby="signals" className="space-y-2">
        <h2 id="signals" className="font-medium">
          Proctoring signals
        </h2>
        {counts.size === 0 ? (
          <p className="text-sm text-muted-foreground">No signals were recorded.</p>
        ) : (
          <ul className="flex flex-wrap gap-2">
            {[...counts].map(([type, n]) => (
              <li key={type}>
                <Badge variant={SUSPICIOUS.has(type) ? "outline" : "secondary"} className="tabular-nums">
                  {type.replace("_", " ")} × {n}
                </Badge>
              </li>
            ))}
          </ul>
        )}
        <p className="text-xs text-muted-foreground">Signals are evidence for a person to review, not a verdict.</p>
      </section>
    </div>
  );
}
