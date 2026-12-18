import type { QuestionBlock } from "@/lib/cbt/types";
import { htmlToText } from "@/lib/cbt/format";

export function QuestionBody({ blocks }: { blocks: QuestionBlock[] }) {
  const ordered = [...blocks].sort((a, b) => a.order - b.order);
  return (
    <div className="space-y-3">
      {ordered.map((block) => {
        const c = block.content;
        switch (block.block_type) {
          case "paragraph":
          case "callout":
            return (
              <p key={block.order} className="whitespace-pre-line text-base leading-7">
                {htmlToText(String(c.html ?? ""))}
              </p>
            );
          case "heading":
            return (
              <h3 key={block.order} className="text-lg font-semibold">
                {htmlToText(String(c.html ?? ""))}
              </h3>
            );
          case "equation":
            return (
              <p key={block.order} className="overflow-x-auto font-mono text-sm tabular-nums">
                {String(c.latex ?? "")}
              </p>
            );
          case "divider":
            return <hr key={block.order} />;
          default:
            return (
              <p key={block.order} className="rounded-md border border-dashed p-3 text-sm text-muted-foreground">
                A {block.block_type} item belongs here but cannot be shown in this view yet.
              </p>
            );
        }
      })}
    </div>
  );
}
