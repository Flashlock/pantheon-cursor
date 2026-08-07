import type { StreamEvent } from "../types";

/** Compact task lines from ACP plan/todos payloads (never raw JSON). */
export function planOrTodosMarkdown(event: StreamEvent): string {
  if (typeof event.text === "string" && event.text.trim()) {
    return event.text;
  }
  if (typeof event.content === "string" && event.content.trim()) {
    return event.content;
  }
  const todos = Array.isArray(event.todos)
    ? event.todos
    : Array.isArray(event.plan)
      ? event.plan
      : typeof event.plan === "object" &&
          event.plan !== null &&
          Array.isArray((event.plan as { entries?: unknown }).entries)
        ? (event.plan as { entries: unknown[] }).entries
        : null;
  if (todos) {
    const lines = todos
      .map((item) => {
        if (typeof item === "string") return item.trim();
        if (item && typeof item === "object") {
          const record = item as Record<string, unknown>;
          const content = record.content ?? record.title ?? record.text;
          return typeof content === "string" ? content.trim() : "";
        }
        return "";
      })
      .filter(Boolean);
    if (lines.length) return lines.map((line) => `- ${line}`).join("\n");
  }
  if (typeof event.plan === "string" && event.plan.trim()) {
    return event.plan;
  }
  return "";
}
