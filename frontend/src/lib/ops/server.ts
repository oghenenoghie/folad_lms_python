import "server-only";
import { djangoFetch } from "@/lib/session";
import type { Envelope, Paginated } from "@/lib/api-types";
import type { Ref, School, Student, Term, Year } from "@/lib/ops/types";

/** Returns the rows, or null when the API refused (usually a missing permission). */
export async function getList<T>(path: string, params: Record<string, string | undefined> = {}): Promise<T[] | null> {
  const s = new URLSearchParams({ page_size: "200" });
  for (const [k, v] of Object.entries(params)) if (v) s.set(k, v);
  const res = await djangoFetch(`${path}?${s}`);
  if (!res.ok) return null;
  const body: Envelope<Paginated<T>> = await res.json();
  return body.success && body.data ? body.data.results : null;
}

export async function getOne<T>(path: string): Promise<T | null> {
  const res = await djangoFetch(path);
  if (!res.ok) return null;
  const body: Envelope<T> = await res.json();
  return body.success ? body.data : null;
}

export const byId = <T extends { public_id: string }>(rows: T[] | null) => new Map((rows ?? []).map((r) => [r.public_id, r]));

export const studentName = (s?: Student) => (s ? `${s.first_name} ${s.last_name}` : "Unknown student");

export async function getLookups() {
  const [students, terms, years, schools] = await Promise.all([
    getList<Student>("/api/v1/students"),
    getList<Term>("/api/v1/terms"),
    getList<Year>("/api/v1/academic-years"),
    getList<School>("/api/v1/schools"),
  ]);
  const yearById = byId(years);
  const termLabel = (t: Term) => `${yearById.get(t.academic_year)?.name ?? ""} ${t.name}`.trim();
  const studentRefs: Ref[] = (students ?? []).map((s) => ({ value: s.public_id, label: `${s.first_name} ${s.last_name} (${s.admission_number})` }));
  const termRefs: Ref[] = (terms ?? []).map((t) => ({ value: t.public_id, label: termLabel(t) }));
  const yearRefs: Ref[] = (years ?? []).map((y) => ({ value: y.public_id, label: y.name }));
  const schoolRefs: Ref[] = (schools ?? []).map((s) => ({ value: s.public_id, label: s.name }));
  return {
    students: byId(students),
    terms: byId(terms),
    termLabel,
    studentRefs,
    termRefs,
    yearRefs,
    schoolRefs,
  };
}
