import type { Metadata } from "next";
import Link from "next/link";
import { ClipboardList } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getMyCandidates } from "@/lib/cbt/server";
import { formatDateTime } from "@/lib/cbt/format";
import type { MyCandidate } from "@/lib/cbt/types";

export const metadata: Metadata = { title: "My exams" };

function statusOf(c: MyCandidate): { label: string; variant: "default" | "secondary" | "outline" } {
  const a = c.attempt;
  if (a?.status === "in_progress") return { label: "In progress", variant: "default" };
  if (a && a.status !== "not_started") return { label: "Completed", variant: "secondary" };
  if (!c.is_eligible) return { label: "Not eligible", variant: "outline" };
  return { label: c.exam.status === "published" ? "Available" : "Scheduled", variant: "outline" };
}

export default async function MyExamsPage() {
  const candidates = await getMyCandidates();

  return (
    <div className="mx-auto max-w-5xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-semibold">My exams</h1>
        <p className="text-sm text-muted-foreground">Computer-based exams you have been assigned to</p>
      </div>

      {candidates === null ? (
        <p className="text-sm text-muted-foreground">Your account is not linked to a student record.</p>
      ) : candidates.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed py-16 text-center">
          <ClipboardList className="h-8 w-8 text-muted-foreground" />
          <p className="font-medium">No exams assigned</p>
          <p className="text-sm text-muted-foreground">Exams appear here once your school assigns you as a candidate.</p>
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Exam</TableHead>
              <TableHead>Subject</TableHead>
              <TableHead>Window</TableHead>
              <TableHead className="text-right">Duration</TableHead>
              <TableHead>Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {candidates.map((c) => {
              const s = statusOf(c);
              return (
                <TableRow key={c.public_id}>
                  <TableCell>
                    <Link href={`/exams/${c.public_id}`} className="font-medium underline-offset-4 hover:underline">
                      {c.exam.name}
                    </Link>
                    <p className="font-mono text-xs text-muted-foreground">{c.exam.code}</p>
                  </TableCell>
                  <TableCell>{c.exam.subject}</TableCell>
                  <TableCell className="text-sm tabular-nums">
                    {formatDateTime(c.exam.start_at)} – {formatDateTime(c.exam.end_at)}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{c.exam.duration_minutes} min</TableCell>
                  <TableCell>
                    <Badge variant={s.variant}>{s.label}</Badge>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
