"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Flag, Loader2, TriangleAlert, WifiOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { cn } from "@/lib/utils";
import { QuestionBody } from "@/components/cbt/question-body";
import { QUESTION_TYPE_LABELS, SUPPORTED_TYPES, formatClock, htmlToText } from "@/lib/cbt/format";
import type { AttemptDetail, DeliveredQuestion, ProctorEvent } from "@/lib/cbt/types";

type Response = Record<string, unknown> | null;
type SaveState = "idle" | "saving" | "saved" | "error";

const API = "/api/cbt/my";

async function call(path: string, method: "GET" | "POST", body?: unknown) {
  const res = await fetch(`${API}/${path}`, {
    method,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
  const json = await res.json().catch(() => null);
  return { ok: res.ok && json?.success !== false, status: res.status, json, date: res.headers.get("date") };
}

function hasAnswer(response: Response): boolean {
  if (!response) return false;
  return Object.values(response).some((v) => (Array.isArray(v) ? v.length > 0 : v !== "" && v !== null && v !== undefined));
}

export function AttemptWorkspace({ initial }: { initial: AttemptDetail }) {
  const router = useRouter();
  const attemptId = initial.attempt.public_id;
  const [questions, setQuestions] = useState<DeliveredQuestion[]>(initial.questions);
  const [index, setIndex] = useState(0);
  const [save, setSave] = useState<SaveState>("idle");
  const [online, setOnline] = useState(true);
  const [confirming, setConfirming] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [remaining, setRemaining] = useState<number | null>(null);

  const expiresAt = initial.attempt.expires_at ? new Date(initial.attempt.expires_at).getTime() : null;
  // serverOffset = serverNow - clientNow; keeps the countdown honest on a wrong device clock.
  const offsetRef = useRef(0);
  const submittedRef = useRef(false);
  const timers = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());
  const pending = useRef<Map<string, { response: Record<string, unknown>; spent: number }>>(new Map());
  const shownAt = useRef(0);

  const current = questions[index];

  // --- answer persistence ---
  const persist = useCallback(
    async (examQuestion: string, response: Record<string, unknown>, spent: number) => {
      setSave("saving");
      const r = await call(`attempts/${attemptId}/answers`, "POST", {
        exam_question: examQuestion,
        response,
        time_spent_seconds: spent,
      }).catch(() => null);
      if (r?.ok) {
        pending.current.delete(examQuestion);
        setSave(pending.current.size === 0 ? "saved" : "saving");
      } else if (r && (r.status === 400 || r.status === 404)) {
        // the server refused (expired/closed) — retrying will not help
        pending.current.delete(examQuestion);
        setSave("error");
        setError(r.json?.message ?? "Your answer could not be saved.");
      } else {
        setSave("error");
      }
    },
    [attemptId],
  );

  // --- submit (also used by the expiry path) ---
  const submit = useCallback(async () => {
    if (submittedRef.current) return;
    submittedRef.current = true;
    setSubmitting(true);
    setError(null);
    // flush anything still waiting on a debounce before closing the attempt
    for (const t of timers.current.values()) clearTimeout(t);
    timers.current.clear();
    for (const [eq, p] of pending.current) {
      await call(`attempts/${attemptId}/answers`, "POST", {
        exam_question: eq,
        response: p.response,
        time_spent_seconds: p.spent,
      }).catch(() => undefined);
    }
    pending.current.clear();
    const r = await call(`attempts/${attemptId}/submit`, "POST");
    // 409 = already submitted/expired server-side: the result page is the right place either way
    if (r.ok || r.status === 409 || r.status === 422) {
      router.replace(`/exams/attempt/${attemptId}/result`);
      router.refresh();
      return;
    }
    submittedRef.current = false;
    setSubmitting(false);
    setError(r.json?.message ?? "Could not submit. Check your connection and try again.");
  }, [attemptId, router]);

  useEffect(() => {
    shownAt.current = Date.now();
  }, []);

  // --- clock sync + countdown ---
  useEffect(() => {
    let cancelled = false;
    call(`attempts/${attemptId}/heartbeat`, "POST").then((r) => {
      if (cancelled || !r.date) return;
      offsetRef.current = new Date(r.date).getTime() - Date.now();
    });
    const tick = () => {
      if (expiresAt === null) return;
      const left = (expiresAt - (Date.now() + offsetRef.current)) / 1000;
      setRemaining(left);
      if (left <= 0) void submit();
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [attemptId, expiresAt, submit]);

  // --- heartbeat every 30s ---
  useEffect(() => {
    const id = setInterval(() => {
      call(`attempts/${attemptId}/heartbeat`, "POST").then((r) => {
        if (r.ok && r.json?.data?.attempt?.status && r.json.data.attempt.status !== "in_progress") {
          void submit();
        }
      });
    }, 30_000);
    return () => clearInterval(id);
  }, [attemptId, submit]);

  // --- proctoring signals: logged, never blocking ---
  const logEvent = useCallback(
    (event_type: ProctorEvent) => {
      if (submittedRef.current) return;
      void call(`attempts/${attemptId}/events`, "POST", {
        event_type,
        client_event_id: crypto.randomUUID(),
        metadata: {},
      }).catch(() => undefined);
    },
    [attemptId],
  );

  useEffect(() => {
    const onVis = () => logEvent(document.hidden ? "tab_hidden" : "tab_visible");
    const onBlur = () => logEvent("window_blur");
    const onFocus = () => logEvent("window_focus");
    const onFs = () => logEvent(document.fullscreenElement ? "fullscreen_enter" : "fullscreen_exit");
    const onCopy = () => logEvent("copy_attempt");
    const onPaste = () => logEvent("paste_attempt");
    const onCtx = () => logEvent("right_click");
    const onOffline = () => {
      setOnline(false);
      logEvent("disconnect");
    };
    const onOnline = () => {
      setOnline(true);
      logEvent("reconnect");
      // push anything that failed while offline
      for (const [eq, p] of pending.current) void persist(eq, p.response, p.spent);
    };
    document.addEventListener("visibilitychange", onVis);
    window.addEventListener("blur", onBlur);
    window.addEventListener("focus", onFocus);
    document.addEventListener("fullscreenchange", onFs);
    document.addEventListener("copy", onCopy);
    document.addEventListener("paste", onPaste);
    document.addEventListener("contextmenu", onCtx);
    window.addEventListener("offline", onOffline);
    window.addEventListener("online", onOnline);
    return () => {
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("blur", onBlur);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("fullscreenchange", onFs);
      document.removeEventListener("copy", onCopy);
      document.removeEventListener("paste", onPaste);
      document.removeEventListener("contextmenu", onCtx);
      window.removeEventListener("offline", onOffline);
      window.removeEventListener("online", onOnline);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [logEvent]);

  // warn before an accidental tab close while the attempt is live
  useEffect(() => {
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (!submittedRef.current) e.preventDefault();
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, []);

  const setResponse = useCallback(
    (examQuestion: string, response: Record<string, unknown> | null, debounceMs: number) => {
      setQuestions((qs) => qs.map((q) => (q.exam_question === examQuestion ? { ...q, response } : q)));
      if (response === null) return;
      const spent = Math.round((Date.now() - shownAt.current) / 1000);
      pending.current.set(examQuestion, { response, spent });
      const existing = timers.current.get(examQuestion);
      if (existing) clearTimeout(existing);
      setSave("saving");
      timers.current.set(
        examQuestion,
        setTimeout(() => {
          timers.current.delete(examQuestion);
          void persist(examQuestion, response, spent);
        }, debounceMs),
      );
    },
    [persist],
  );

  const toggleFlag = useCallback(
    async (q: DeliveredQuestion) => {
      const next = !q.flagged;
      setQuestions((qs) => qs.map((x) => (x.exam_question === q.exam_question ? { ...x, flagged: next } : x)));
      const r = await call(`attempts/${attemptId}/flag`, "POST", { exam_question: q.exam_question, flagged: next }).catch(() => null);
      if (!r?.ok) {
        setQuestions((qs) => qs.map((x) => (x.exam_question === q.exam_question ? { ...x, flagged: !next } : x)));
      }
    },
    [attemptId],
  );

  const goTo = (i: number) => {
    shownAt.current = Date.now();
    setIndex(Math.min(Math.max(i, 0), questions.length - 1));
  };

  const answered = useMemo(() => questions.filter((q) => hasAnswer(q.response)).length, [questions]);
  const flaggedCount = useMemo(() => questions.filter((q) => q.flagged).length, [questions]);
  const lowTime = remaining !== null && remaining <= 300;

  if (!current) {
    return <p className="p-6 text-sm text-muted-foreground">This exam has no questions.</p>;
  }

  return (
    <div className="mx-auto grid max-w-6xl gap-6 p-4 md:p-6 lg:grid-cols-[1fr_16rem]">
      <div className="space-y-4">
        <div className="sticky top-0 z-10 -mx-4 flex items-center justify-between gap-3 border-b bg-background/95 px-4 py-3 backdrop-blur md:-mx-6 md:px-6">
          <p className="text-sm text-muted-foreground tabular-nums">
            Question {index + 1} of {questions.length} · {answered} answered
          </p>
          <div className="flex items-center gap-3">
            <SaveIndicator state={save} online={online} />
            <div
              role="timer"
              aria-label="Time remaining"
              className={cn("font-mono text-lg font-semibold tabular-nums", lowTime && "text-destructive")}
            >
              {remaining === null ? "--:--" : formatClock(remaining)}
            </div>
          </div>
        </div>

        {error && (
          <div role="alert" className="flex items-start gap-2 rounded-md border border-destructive/40 p-3 text-sm text-destructive">
            <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <section aria-labelledby="q-title" className="space-y-5 rounded-lg border p-5">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="q-title" className="sr-only">
              Question {index + 1}
            </h2>
            <Badge variant="secondary">{QUESTION_TYPE_LABELS[current.snapshot.question_type] ?? current.snapshot.question_type}</Badge>
            <span className="text-sm text-muted-foreground tabular-nums">{current.marks} marks</span>
          </div>
          <QuestionBody blocks={current.snapshot.blocks} />
          <AnswerInput q={current} onChange={(r, d) => setResponse(current.exam_question, r, d)} />
        </section>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button variant="secondary" onClick={() => toggleFlag(current)} aria-pressed={current.flagged}>
            <Flag className={cn("h-4 w-4", current.flagged && "fill-current")} />
            {current.flagged ? "Flagged for review" : "Flag for review"}
          </Button>
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => goTo(index - 1)} disabled={index === 0}>
              Previous
            </Button>
            {index < questions.length - 1 ? (
              <Button onClick={() => goTo(index + 1)}>Next</Button>
            ) : (
              <Button onClick={() => setConfirming(true)} disabled={submitting}>
                Review and submit
              </Button>
            )}
          </div>
        </div>
      </div>

      <aside aria-label="Question navigator" className="space-y-4 lg:sticky lg:top-20 lg:self-start">
        <div className="grid grid-cols-6 gap-2 sm:grid-cols-8 lg:grid-cols-5">
          {questions.map((q, i) => {
            const done = hasAnswer(q.response);
            return (
              <button
                key={q.exam_question}
                type="button"
                onClick={() => goTo(i)}
                aria-label={`Question ${i + 1}${done ? ", answered" : ", not answered"}${q.flagged ? ", flagged" : ""}`}
                aria-current={i === index ? "true" : undefined}
                className={cn(
                  "relative flex h-9 items-center justify-center rounded-md border text-sm tabular-nums transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
                  done ? "bg-primary text-primary-foreground" : "bg-background hover:bg-accent",
                  i === index && "ring-2 ring-ring ring-offset-2 ring-offset-background",
                )}
              >
                {i + 1}
                {q.flagged && <Flag aria-hidden className="absolute -right-1 -top-1 h-3 w-3 fill-current text-destructive" />}
              </button>
            );
          })}
        </div>
        <p className="text-xs text-muted-foreground">Filled = answered. A flag marks a question you want to revisit.</p>
        <Button className="w-full" onClick={() => setConfirming(true)} disabled={submitting}>
          {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
          Submit exam
        </Button>
      </aside>

      <AlertDialog open={confirming} onOpenChange={setConfirming}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Submit your exam?</AlertDialogTitle>
            <AlertDialogDescription>
              You have answered {answered} of {questions.length} questions
              {flaggedCount > 0 ? ` and flagged ${flaggedCount}` : ""}.{" "}
              {questions.length - answered > 0
                ? `${questions.length - answered} will be left blank. `
                : ""}
              You cannot change your answers after submitting.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Keep working</AlertDialogCancel>
            <AlertDialogAction onClick={() => void submit()}>Submit</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

function SaveIndicator({ state, online }: { state: SaveState; online: boolean }) {
  if (!online) {
    return (
      <span className="flex items-center gap-1 text-xs text-destructive" role="status">
        <WifiOff className="h-3.5 w-3.5" /> Offline — answers will sync when you reconnect
      </span>
    );
  }
  const text = { idle: "", saving: "Saving…", saved: "All answers saved", error: "Not saved — retrying" }[state];
  return (
    <span className={cn("text-xs text-muted-foreground", state === "error" && "text-destructive")} role="status" aria-live="polite">
      {text}
    </span>
  );
}

function AnswerInput({ q, onChange }: { q: DeliveredQuestion; onChange: (r: Record<string, unknown> | null, debounceMs: number) => void }) {
  const type = q.snapshot.question_type;
  const options = [...q.snapshot.options].sort((a, b) => a.order - b.order);
  const response = q.response ?? {};

  if (!SUPPORTED_TYPES.has(type)) {
    return (
      <p role="note" className="rounded-md border border-dashed p-3 text-sm text-muted-foreground">
        This question type ({QUESTION_TYPE_LABELS[type] ?? type}) cannot be answered in the browser yet. Tell your invigilator.
      </p>
    );
  }

  if (type === "single_choice" || type === "true_false" || type === "image_selection") {
    const selected = response.selected_option_label as string | undefined;
    return (
      <fieldset className="space-y-2">
        <legend className="sr-only">Choose one answer</legend>
        {options.map((o) => (
          <label
            key={o.label}
            className={cn(
              "flex cursor-pointer items-start gap-3 rounded-md border p-3 transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ring",
              selected === o.label ? "border-primary bg-accent" : "hover:bg-accent/50",
            )}
          >
            <input
              type="radio"
              name={q.exam_question}
              className="mt-1"
              checked={selected === o.label}
              onChange={() => onChange({ selected_option_label: o.label }, 0)}
            />
            <span className="text-base">
              <span className="mr-2 font-mono text-sm text-muted-foreground">{o.label}</span>
              {htmlToText(String(o.content.text ?? ""))}
            </span>
          </label>
        ))}
      </fieldset>
    );
  }

  if (type === "multiple_choice") {
    const selected = (response.selected_option_labels as string[] | undefined) ?? [];
    return (
      <fieldset className="space-y-2">
        <legend className="sr-only">Choose all that apply</legend>
        {options.map((o) => {
          const on = selected.includes(o.label);
          return (
            <label
              key={o.label}
              className={cn(
                "flex cursor-pointer items-start gap-3 rounded-md border p-3 transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-ring",
                on ? "border-primary bg-accent" : "hover:bg-accent/50",
              )}
            >
              <input
                type="checkbox"
                className="mt-1"
                checked={on}
                onChange={() => {
                  const next = on ? selected.filter((l) => l !== o.label) : [...selected, o.label];
                  onChange({ selected_option_labels: next }, 0);
                }}
              />
              <span className="text-base">
                <span className="mr-2 font-mono text-sm text-muted-foreground">{o.label}</span>
                {htmlToText(String(o.content.text ?? ""))}
              </span>
            </label>
          );
        })}
      </fieldset>
    );
  }

  if (type === "numeric") {
    const id = `num-${q.exam_question}`;
    return (
      <div className="max-w-xs space-y-2">
        <Label htmlFor={id}>Your answer</Label>
        <Input
          id={id}
          inputMode="decimal"
          className="tabular-nums"
          defaultValue={response.value !== undefined ? String(response.value) : ""}
          onChange={(e) => {
            const raw = e.target.value.trim();
            if (raw === "") return onChange({ value: "" }, 600);
            const n = Number(raw);
            if (Number.isFinite(n)) onChange({ value: n }, 600);
          }}
        />
      </div>
    );
  }

  // short_answer / long_answer — marked by a person
  const id = `txt-${q.exam_question}`;
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>Your answer</Label>
      <Textarea
        id={id}
        maxLength={4000}
        className={type === "long_answer" ? "min-h-56" : "min-h-24"}
        defaultValue={typeof response.text === "string" ? response.text : ""}
        onChange={(e) => onChange({ text: e.target.value }, 800)}
      />
    </div>
  );
}
