"use server";

import { redirect } from "next/navigation";
import { authorizedDjangoFetch } from "@/lib/session";
import type { Envelope } from "@/lib/api-types";
import type { AttemptDetail } from "@/lib/cbt/types";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Starts, or resumes, the signed-in student's attempt (the API is
 * idempotent) and moves them into the workspace. Returns an error message
 * only on failure; success redirects. */
export async function startAttempt(candidateId: string): Promise<{ error: string }> {
  if (!UUID.test(candidateId)) return { error: "Invalid exam." };
  const res = await authorizedDjangoFetch(`/api/v1/cbt/my/candidates/${candidateId}/start-attempt`, { method: "POST" });
  const body: Envelope<AttemptDetail> = await res.json().catch(() => ({ success: false, data: null, message: null, errors: null }));
  if (!res.ok || !body.success || !body.data) {
    return { error: body.message ?? "This exam cannot be started right now." };
  }
  redirect(`/exams/attempt/${body.data.attempt.public_id}`);
}

import { revalidatePath } from "next/cache";
import { toActionResult, type ActionResult } from "@/lib/action-result";

async function post(path: string): Promise<ActionResult> {
  const res = await authorizedDjangoFetch(path, { method: "POST" });
  return toActionResult(res);
}

export async function publishExam(id: string) {
  if (!UUID.test(id)) return { success: false, message: "Invalid exam.", errors: null, data: null } as ActionResult;
  const r = await post(`/api/v1/cbt/exams/${id}/publish`);
  if (r.success) {
    revalidatePath("/cbt/exams");
    revalidatePath(`/cbt/exams/${id}`);
  }
  return r;
}

export async function archiveExam(id: string) {
  if (!UUID.test(id)) return { success: false, message: "Invalid exam.", errors: null, data: null } as ActionResult;
  const r = await post(`/api/v1/cbt/exams/${id}/archive`);
  if (r.success) {
    revalidatePath("/cbt/exams");
    revalidatePath(`/cbt/exams/${id}`);
  }
  return r;
}

export async function decideQuestion(id: string, decision: "approve" | "reject" | "submit") {
  if (!UUID.test(id) || !["approve", "reject", "submit"].includes(decision)) {
    return { success: false, message: "Invalid request.", errors: null, data: null } as ActionResult;
  }
  const r = await post(`/api/v1/cbt/questions/${id}/${decision}`);
  if (r.success) revalidatePath("/cbt/questions");
  return r;
}

export async function gradeAnswer(answerId: string, examId: string, attemptId: string, marks: string) {
  const fail = (message: string) => ({ success: false, message, errors: null, data: null }) as ActionResult;
  if (![answerId, examId, attemptId].every((v) => UUID.test(v))) return fail("Invalid request.");
  if (!/^\d{1,6}(\.\d{1,2})?$/.test(marks)) return fail("Enter marks as a number with at most two decimals.");
  const res = await authorizedDjangoFetch(`/api/v1/cbt/answers/${answerId}/grade`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ marks_awarded: marks }),
  });
  const r = await toActionResult(res);
  if (r.success) {
    revalidatePath(`/cbt/exams/${examId}/attempts/${attemptId}`);
    revalidatePath(`/cbt/exams/${examId}`);
  }
  return r;
}
