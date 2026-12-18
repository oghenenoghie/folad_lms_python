import "server-only";
import { djangoFetch } from "@/lib/session";
import type { Envelope, Paginated } from "@/lib/api-types";
import type { AttemptDetail, MyCandidate } from "@/lib/cbt/types";

export async function getMyCandidates(): Promise<MyCandidate[] | null> {
  const res = await djangoFetch("/api/v1/cbt/my/candidates?page_size=100");
  if (!res.ok) return null;
  const body: Envelope<Paginated<MyCandidate>> = await res.json();
  return body.success && body.data ? body.data.results : null;
}

export async function getMyAttempt(attemptId: string): Promise<AttemptDetail | null> {
  const res = await djangoFetch(`/api/v1/cbt/my/attempts/${attemptId}`);
  if (!res.ok) return null;
  const body: Envelope<AttemptDetail> = await res.json();
  return body.success ? body.data : null;
}

async function getData<T>(path: string): Promise<T | null> {
  const res = await djangoFetch(path);
  if (!res.ok) return null;
  const body: Envelope<T> = await res.json();
  return body.success ? body.data : null;
}

async function getList<T>(path: string): Promise<T[] | null> {
  const data = await getData<Paginated<T>>(path);
  return data ? data.results : null;
}

export const getStaffExams = () => getList<import("@/lib/cbt/types").StaffExam>("/api/v1/cbt/exams?page_size=100");
export const getStaffExam = (id: string) => getData<import("@/lib/cbt/types").StaffExam>(`/api/v1/cbt/exams/${id}`);
export const getExamLive = (id: string) =>
  getData<{ server_time: string; candidates: import("@/lib/cbt/types").LiveCandidate[] }>(`/api/v1/cbt/exams/${id}/live`);
export const getExamAnalytics = (id: string) =>
  getData<{ summary: import("@/lib/cbt/types").ExamSummary; items: import("@/lib/cbt/types").ItemAnalysis[] }>(
    `/api/v1/cbt/exams/${id}/analytics`,
  );
export const getStaffQuestions = (status?: string) =>
  getList<import("@/lib/cbt/types").StaffQuestion>(
    `/api/v1/cbt/questions?page_size=100${status ? `&status=${encodeURIComponent(status)}` : ""}`,
  );

export const getExamAttempts = (id: string) =>
  getList<import("@/lib/cbt/types").StaffAttempt>(`/api/v1/cbt/exams/${id}/attempts?page_size=100`);
export const getExamAttemptDetail = (id: string, attemptId: string) =>
  getData<{
    attempt: import("@/lib/cbt/types").StaffAttempt;
    answers: import("@/lib/cbt/types").StaffAnswer[];
    events: import("@/lib/cbt/types").AttemptEventRow[];
  }>(`/api/v1/cbt/exams/${id}/attempts/${attemptId}`);
export const getExamQuestions = (id: string) =>
  getList<import("@/lib/cbt/types").StaffExamQuestion>(`/api/v1/cbt/exams/${id}/questions?page_size=200`);
