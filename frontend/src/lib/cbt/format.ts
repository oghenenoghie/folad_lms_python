const ENTITIES: Record<string, string> = { "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'", "&nbsp;": " " };

/** Question authors store HTML. Until a vetted sanitiser is added, blocks are
 * rendered as plain text (React escapes it), so stored markup can never run
 * script in a candidate's browser. Paragraph breaks are kept. */
export function htmlToText(html: string): string {
  return html
    .replace(/<\s*(script|style)[^>]*>[\s\S]*?<\s*\/\s*\1\s*>/gi, "")
    .replace(/<\s*(br|\/p|\/div|\/li|\/h[1-6])\s*\/?>/gi, "\n")
    .replace(/<[^>]*>/g, "")
    .replace(/&(amp|lt|gt|quot|nbsp|#39);/g, (m) => ENTITIES[m] ?? m)
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

export function formatClock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return h > 0 ? `${h}:${pad(m)}:${pad(sec)}` : `${pad(m)}:${pad(sec)}`;
}

export function formatDateTime(iso: string | null): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));
}

export const QUESTION_TYPE_LABELS: Record<string, string> = {
  single_choice: "Single choice",
  multiple_choice: "Multiple choice",
  true_false: "True or false",
  short_answer: "Short answer",
  long_answer: "Long answer",
  numeric: "Numeric",
  matching: "Matching",
  ordering: "Ordering",
  drag_drop: "Drag and drop",
  hotspot: "Hotspot",
  label_diagram: "Label diagram",
  image_selection: "Image selection",
};

/** Types a candidate can answer in the browser today. matching/ordering
 * need their items delivered (currently stripped with the answer key);
 * hotspot/diagram/drag types need media URLs the API does not yet expose. */
export const SUPPORTED_TYPES = new Set([
  "single_choice",
  "multiple_choice",
  "true_false",
  "short_answer",
  "long_answer",
  "numeric",
  "image_selection",
]);

/** Exam.instructions is a free-form JSON field with no documented shape.
 * Accepts a string, {html|text}, {blocks:[{content:{html|text}}]} or a list
 * of those, and returns plain text ("" when there is nothing to show). */
export function instructionsToText(value: unknown): string {
  if (typeof value === "string") return htmlToText(value);
  if (Array.isArray(value)) return value.map(instructionsToText).filter(Boolean).join("\n\n");
  if (value && typeof value === "object") {
    const o = value as Record<string, unknown>;
    for (const key of ["html", "text"]) if (typeof o[key] === "string") return htmlToText(o[key] as string);
    if (o.content) return instructionsToText(o.content);
    if (o.blocks) return instructionsToText(o.blocks);
  }
  return "";
}
