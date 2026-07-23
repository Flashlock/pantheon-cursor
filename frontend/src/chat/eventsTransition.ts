import type { StreamEvent } from "../types";

/** Preserve optimistic transcript rows when switching onto a newly created chat id. */
export function eventsForChatTransition(
  eventsByChat: Record<string, StreamEvent[]>,
  chatId: string,
): Record<string, StreamEvent[]> {
  if ((eventsByChat[chatId] || []).length > 0) return eventsByChat;
  return { ...eventsByChat, [chatId]: [] };
}
