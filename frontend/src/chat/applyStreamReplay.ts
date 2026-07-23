import type { StreamEvent } from "../types";
import { normalizeUserMessageText } from "./groupTranscript";

/** Merge SSE history replay onto any optimistic client rows for the chat. */
export function applyStreamReplay(existing: StreamEvent[], replay: StreamEvent[]): StreamEvent[] {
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
