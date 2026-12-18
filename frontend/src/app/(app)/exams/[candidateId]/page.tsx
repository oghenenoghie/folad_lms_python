import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { StartButton } from "@/components/cbt/start-button";
import { getMyCandidates } from "@/lib/cbt/server";
import { formatDateTime, instructionsToText } from "@/lib/cbt/format";

export const metadata: Metadata = { title: "Exam instructions" };

export default async function ExamInstructionsPage({ params }: { params: Promise<{ candidateId: string }> }) {
  const { candidateId } = await params;
  const candidates = await getMyCandidates();
  const c = candidates?.find((x) => x.public_id === candidateId);
  if (!c) notFound();

  const a = c.attempt;
  const live = a?.status === "in_progress";
  const done = a !== null && a.status !== "not_started" && !live;
  // "published" is the state in which the API accepts attempts; the server also
  // enforces the start/end window and shows its own message if it is outside it.
  const open = c.exam.status === "published" && c.is_eligible;

  return (
    <div className="mx-auto max-w-3xl space-y-6 p-6">
      <div>
        <p className="font-mono text-xs text-muted-foreground">{c.exam.code}</p>
        <h1 className="text-xl font-semibold">{c.exam.name}</h1>
        <p className="text-sm text-muted-foreground">
          {c.exam.subject} · Candidate {c.candidate_number}
        </p>
      </div>

      <dl className="grid grid-cols-2 gap-4 rounded-lg border p-4 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-muted-foreground">Duration</dt>
          <dd className="font-medium tabular-nums">
            {c.exam.duration_minutes} min
            {c.extra_time_minutes > 0 && <span className="text-muted-foreground"> + {c.extra_time_minutes}</span>}
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Total marks</dt>
          <dd className="font-medium tabular-nums">{c.exam.total_marks}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Pass mark</dt>
          <dd className="font-medium tabular-nums">{c.exam.pass_mark}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Closes</dt>
          <dd className="font-medium">{formatDateTime(c.exam.end_at)}</dd>
        </div>
      </dl>

      <section aria-labelledby="inst" className="space-y-2">
        <h2 id="inst" className="font-medium">
          Instructions
        </h2>
        <p className="whitespace-pre-line text-sm leading-6">{instructionsToText(c.exam.instructions) || "No special instructions."}</p>
        <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
          <li>The timer is kept by the server and keeps running if you close the page.</li>
          <li>Answers save as you work. Switching tabs, leaving full screen and copying are recorded for your invigilator.</li>
          <li>You can flag a question and come back to it before you submit.</li>
        </ul>
      </section>

      <div className="flex items-center gap-3">
        {done ? (
          <>
            <Badge variant="secondary">Completed</Badge>
            <Button asChild>
              <Link href={`/exams/attempt/${a!.public_id}/result`}>View result</Link>
            </Button>
          </>
        ) : live || open ? (
          <StartButton candidateId={c.public_id} resume={live} />
        ) : (
          <p className="text-sm text-muted-foreground">
            {!c.is_eligible ? "You are not eligible to sit this exam. Speak to your invigilator." : `This exam is not available yet. Its window is ${formatDateTime(c.exam.start_at)} to ${formatDateTime(c.exam.end_at)}.`}
          </p>
        )}
      </div>
    </div>
  );
}
