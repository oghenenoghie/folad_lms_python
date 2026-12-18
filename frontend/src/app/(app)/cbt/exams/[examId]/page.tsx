import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Flag } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ActionButton } from "@/components/cbt/action-button";
import { getExamAnalytics, getExamAttempts, getExamLive, getStaffExam } from "@/lib/cbt/server";
import { formatClock, formatDateTime } from "@/lib/cbt/format";
import { archiveExam, publishExam } from "@/lib/actions/cbt";

export const metadata: Metadata = { title: "CBT exam" };

const pct = (v: string | number | null) => (v === null || v === undefined ? "—" : Number(v).toFixed(2));

export default async function CbtExamDetailPage({ params }: { params: Promise<{ examId: string }> }) {
  const { examId } = await params;
  const exam = await getStaffExam(examId);
  if (!exam) notFound();
  const [live, analytics, attempts] = await Promise.all([getExamLive(examId), getExamAnalytics(examId), getExamAttempts(examId)]);
  const attemptByCandidate = new Map((attempts ?? []).map((a) => [a.candidate, a.public_id]));
  const s = analytics?.summary;

  return (
    <div className="mx-auto max-w-6xl space-y-8 p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="font-mono text-xs text-muted-foreground">{exam.code}</p>
          <h1 className="text-xl font-semibold">{exam.name}</h1>
          <p className="text-sm text-muted-foreground tabular-nums">
            {formatDateTime(exam.start_at)} – {formatDateTime(exam.end_at)} · {exam.duration_minutes} min · {exam.total_marks} marks
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="secondary" className="capitalize">
            {exam.status}
          </Badge>
          {exam.status === "draft" && (
            <ActionButton action={publishExam.bind(null, examId)} success="Exam published" variant="default">
              Publish
            </ActionButton>
          )}
          {exam.status !== "archived" && exam.status !== "draft" && (
            <ActionButton action={archiveExam.bind(null, examId)} success="Exam archived">
              Archive
            </ActionButton>
          )}
          <Button asChild variant="outline" size="sm">
            <Link href="/cbt/exams">All exams</Link>
          </Button>
        </div>
      </div>

      <section aria-labelledby="live" className="space-y-3">
        <h2 id="live" className="font-medium">
          Candidates
        </h2>
        {live === null ? (
          <p className="text-sm text-muted-foreground">You don&apos;t have access to live candidate status.</p>
        ) : live.candidates.length === 0 ? (
          <p className="text-sm text-muted-foreground">No candidates assigned yet.</p>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Candidate</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Answered</TableHead>
                <TableHead className="text-right">Time left</TableHead>
                <TableHead>Last activity</TableHead>
                <TableHead className="w-24" />
              </TableRow>
            </TableHeader>
            <TableBody>
              {live.candidates.map((c) => (
                <TableRow key={c.candidate}>
                  <TableCell>
                    <span className="font-medium">{c.student_name}</span>
                    <p className="font-mono text-xs text-muted-foreground">{c.candidate_number}</p>
                  </TableCell>
                  <TableCell className="space-x-2">
                    <Badge variant="outline" className="capitalize">
                      {c.status.replace("_", " ")}
                    </Badge>
                    {c.flagged_for_review && (
                      <Badge variant="destructive">
                        <Flag className="h-3 w-3" /> Review
                      </Badge>
                    )}
                    {!c.is_eligible && <Badge variant="secondary">Not eligible</Badge>}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {c.answered_count} / {c.total_questions}
                  </TableCell>
                  <TableCell className="text-right font-mono tabular-nums">
                    {c.seconds_remaining === null ? "—" : formatClock(c.seconds_remaining)}
                  </TableCell>
                  <TableCell className="text-sm">{formatDateTime(c.last_activity_at)}</TableCell>
                  <TableCell>
                    {attemptByCandidate.has(c.candidate) && (
                      <Link
                        href={`/cbt/exams/${examId}/attempts/${attemptByCandidate.get(c.candidate)}`}
                        className="text-sm underline-offset-4 hover:underline"
                      >
                        Review
                      </Link>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        <p className="text-xs text-muted-foreground">Refresh the page to update. Live push is not built yet.</p>
      </section>

      <section aria-labelledby="results" className="space-y-3">
        <h2 id="results" className="font-medium">
          Results
        </h2>
        {!s ? (
          <p className="text-sm text-muted-foreground">You don&apos;t have access to analytics.</p>
        ) : (
          <>
            <dl className="grid grid-cols-2 gap-4 rounded-lg border p-4 text-sm sm:grid-cols-5">
              {[
                ["Candidates", s.total_candidates],
                ["Started", s.attempts_started],
                ["Finalised", s.finalized_attempts],
                ["Average", s.average_percentage === null ? "—" : `${s.average_percentage}%`],
                ["Pass rate", s.pass_rate === null ? "—" : `${s.pass_rate}%`],
              ].map(([k, v]) => (
                <div key={k as string}>
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd className="text-lg font-semibold tabular-nums">{v}</dd>
                </div>
              ))}
            </dl>
            {analytics && analytics.items.length > 0 && (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Question</TableHead>
                    <TableHead className="text-right">Answered</TableHead>
                    <TableHead className="text-right">Correct</TableHead>
                    <TableHead className="text-right">Facility</TableHead>
                    <TableHead className="text-right">Discrimination</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {analytics.items.map((i) => (
                    <TableRow key={i.exam_question}>
                      <TableCell className="font-mono text-sm">{i.question_code}</TableCell>
                      <TableCell className="text-right tabular-nums">{i.answered_count}</TableCell>
                      <TableCell className="text-right tabular-nums">{i.correct_count}</TableCell>
                      <TableCell className="text-right tabular-nums">{pct(i.facility_index)}</TableCell>
                      <TableCell className="text-right tabular-nums">{pct(i.discrimination_index)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </>
        )}
      </section>
    </div>
  );
}
