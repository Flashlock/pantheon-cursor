import type { StreamEvent } from "../types";

export function eventsScrollFingerprint(events: StreamEvent[]): string {
  const last = events.at(-1);
  if (!last) return "0";
  const text = last.text ?? (typeof last.content === "string" ? last.content : "");
  return `${events.length}:${last.type}:${last.id ?? ""}:${String(text).length}`;
}

export function shouldAutoScrollOnEvents(
  previousFingerprint: string,
  nextEvents: StreamEvent[],
  pinned: boolean,
): boolean {
  if (!pinned) return false;
  const next = eventsScrollFingerprint(nextEvents);
  return Boolean(previousFingerprint) && next !== previousFingerprint;
}
