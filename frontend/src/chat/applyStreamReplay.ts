import type { StreamEvent } from "../types";
import { normalizeUserMessageText } from "./groupTranscript";

function messageCount(events: StreamEvent[]): number {
  return events.reduce((count, event) => (event.type === "message" ? count + 1 : count), 0);
}

/** Merge SSE/REST history replay onto any optimistic client rows for the chat. */
export function applyStreamReplay(existing: StreamEvent[], replay: StreamEvent[]): StreamEvent[] {
  if (replay.length === 0) return existing;
  if (existing.length === 0) return [...replay];

  // Never let a sparse Cursor/SSE replay erase a longer in-memory transcript.
  if (messageCount(existing) > messageCount(replay)) {
    return existing;
  }

  const last = existing.at(-1);
  if (last?.type !== "message" || last.role !== "user") {
    return [...replay];
  }
  const lastUserInReplay = [...replay]
    .reverse()
    .find((event) => event.type === "message" && event.role === "user");
  if (
    lastUserInReplay &&
    normalizeUserMessageText(lastUserInReplay.text) === normalizeUserMessageText(last.text)
  ) {
    return [...replay];
  }
  return [...replay, last];
}
