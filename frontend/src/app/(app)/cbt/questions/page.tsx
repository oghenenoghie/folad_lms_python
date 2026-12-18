import type { Metadata } from "next";
import Link from "next/link";
import { FileQuestion } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { ActionButton } from "@/components/cbt/action-button";
import { getStaffQuestions } from "@/lib/cbt/server";
import { QUESTION_TYPE_LABELS, htmlToText } from "@/lib/cbt/format";
import { decideQuestion } from "@/lib/actions/cbt";

export const metadata: Metadata = { title: "Question bank" };

const FILTERS = [
  { value: "", label: "All" },
  { value: "draft", label: "Draft" },
  { value: "submitted", label: "Submitted" },
  { value: "review", label: "Under review" },
  { value: "approved", label: "Approved" },
  { value: "published", label: "Published" },
  { value: "archived", label: "Archived" },
];

export default async function QuestionBankPage({ searchParams }: { searchParams: Promise<{ status?: string }> }) {
  const { status } = await searchParams;
  const active = FILTERS.some((f) => f.value === status) ? (status ?? "") : "";
  const questions = await getStaffQuestions(active || undefined);

  return (
    <div className="mx-auto max-w-6xl space-y-6 p-6">
      <div>
        <h1 className="text-xl font-semibold">Question bank</h1>
        <p className="text-sm text-muted-foreground">Review and approve questions before they can be used in exams</p>
      </div>
      <nav aria-label="Filter by status" className="flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <Link
            key={f.value}
            href={f.value ? `/cbt/questions?status=${f.value}` : "/cbt/questions"}
            aria-current={active === f.value ? "page" : undefined}
            className={
              active === f.value
                ? "rounded-md bg-accent px-3 py-1.5 text-sm font-medium"
                : "rounded-md px-3 py-1.5 text-sm text-muted-foreground hover:bg-accent/50"
            }
          >
            {f.label}
          </Link>
        ))}
      </nav>
      {questions === null ? (
        <p className="text-sm text-muted-foreground">You don&apos;t have access to the question bank.</p>
      ) : questions.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed py-16 text-center">
          <FileQuestion className="h-8 w-8 text-muted-foreground" />
          <p className="font-medium">No questions</p>
          <p className="text-sm text-muted-foreground">Nothing matches this filter.</p>
        </div>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Code</TableHead>
              <TableHead>Question</TableHead>
              <TableHead>Type</TableHead>
              <TableHead className="text-right">Marks</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="w-40" />
            </TableRow>
          </TableHeader>
          <TableBody>
            {questions.map((q) => {
              const first = q.blocks.find((b) => b.block_type === "paragraph" || b.block_type === "heading");
              const text = first ? htmlToText(String(first.content.html ?? "")) : "";
              return (
                <TableRow key={q.public_id}>
                  <TableCell className="font-mono text-sm">{q.code}</TableCell>
                  <TableCell className="max-w-md truncate">{text || "(no text block)"}</TableCell>
                  <TableCell>{QUESTION_TYPE_LABELS[q.question_type] ?? q.question_type}</TableCell>
                  <TableCell className="text-right tabular-nums">{q.marks}</TableCell>
                  <TableCell>
                    <Badge variant="outline" className="capitalize">
                      {q.status}
                    </Badge>
                  </TableCell>
                  <TableCell className="space-x-2 text-right">
                    {q.status === "draft" && (
                      <ActionButton action={decideQuestion.bind(null, q.public_id, "submit")} success="Submitted for review">
                        Submit
                      </ActionButton>
                    )}
                    {(q.status === "submitted" || q.status === "review") && (
                      <>
                        <ActionButton action={decideQuestion.bind(null, q.public_id, "approve")} success="Question approved" variant="default">
                          Approve
                        </ActionButton>
                        <ActionButton action={decideQuestion.bind(null, q.public_id, "reject")} success="Sent back to draft" variant="outline">
                          Request changes
                        </ActionButton>
                      </>
                    )}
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
