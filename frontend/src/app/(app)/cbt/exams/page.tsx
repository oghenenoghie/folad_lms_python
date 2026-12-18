import type { Metadata } from "next";
import Link from "next/link";
import { ClipboardList } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ActionButton } from "@/components/cbt/action-button";
import { getStaffExams } from "@/lib/cbt/server";
import { formatDateTime } from "@/lib/cbt/format";
import { publishExam } from "@/lib/actions/cbt";

export const metadata: Metadata = { title: "CBT exams" };

export default async function CbtExamsPage() {
  const exams = await getStaffExams();
  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-semibold">CBT exams</h1>
        <p className="text-sm text-muted-foreground">Publish exams, watch them live and review results</p>
      </div>
      {exams === null ? (
        <p className="text-sm text-muted-foreground">You don&apos;t have access to CBT exams.</p>
      ) : exams.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed py-16 text-center">
          <ClipboardList className="h-8 w-8 text-muted-foreground" />
          <p className="font-medium">No exams yet</p>
          <p className="text-sm text-muted-foreground">Exams created through the API appear here.</p>
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Exam</TableHead>
              <TableHead>Window</TableHead>
              <TableHead className="text-right">Duration</TableHead>
              <TableHead className="text-right">Marks</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="w-24" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {exams.map((e) => (
              <TableRow key={e.public_id}>
                <TableCell>
                  <Link href={`/cbt/exams/${e.public_id}`} className="font-medium underline-offset-4 hover:underline">
                    {e.name}
                  </Link>
                  <p className="font-mono text-xs text-muted-foreground">{e.code}</p>
                </TableCell>
                <TableCell className="text-sm tabular-nums">
                  {formatDateTime(e.start_at)} – {formatDateTime(e.end_at)}
                </TableCell>
                <TableCell className="text-right tabular-nums">{e.duration_minutes} min</TableCell>
                <TableCell className="text-right tabular-nums">{e.total_marks}</TableCell>
                <TableCell>
                  <Badge variant={e.status === "draft" ? "outline" : "secondary"} className="capitalize">
                    {e.status}
                  </Badge>
                </TableCell>
                <TableCell>
                  {e.status === "draft" && (
                    <ActionButton action={publishExam.bind(null, e.public_id)} success="Exam published">
                      Publish
                    </ActionButton>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </div>
  );
}
