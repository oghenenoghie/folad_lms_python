import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import { AttemptWorkspace } from "@/components/cbt/attempt-workspace";
import { getMyAttempt } from "@/lib/cbt/server";

export const metadata: Metadata = { title: "Exam" };

export default async function AttemptPage({ params }: { params: Promise<{ attemptId: string }> }) {
  const { attemptId } = await params;
  const detail = await getMyAttempt(attemptId);
  if (!detail) notFound();
  if (detail.attempt.status !== "in_progress") redirect(`/exams/attempt/${attemptId}/result`);
  return <AttemptWorkspace initial={detail} />;
}
