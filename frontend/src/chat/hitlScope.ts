import type { Chat, HitlItem } from "../types";

export function hitlMatchesChat(item: HitlItem, chat?: Chat): boolean {
  if (!chat) return false;
  if (item.chatId && item.chatId === chat.id) return true;
  if (item.sessionId && chat.sessionId && item.sessionId === chat.sessionId) return true;
  return false;
}

/** Prefer ?hitl= / bootstrap focus, then chat-scoped pending item. */
export function hitlForChat(
  items: HitlItem[],
  chat?: Chat,
  focusedBreakpointId?: string,
): HitlItem | undefined {
  if (focusedBreakpointId) {
    const focused = items.find(
      (item) => item.breakpointId === focusedBreakpointId || item.id === focusedBreakpointId,
    );
    if (focused) return focused;
  }
  return items.find((item) => hitlMatchesChat(item, chat));
}

export function chatIdsWithHitl(items: HitlItem[], chats: Chat[]): Set<string> {
  const ids = new Set<string>();
  for (const item of items) {
    if (item.chatId) {
      ids.add(item.chatId);
      continue;
    }
    if (item.sessionId) {
      const chat = chats.find((entry) => entry.sessionId === item.sessionId);
      if (chat) ids.add(chat.id);
    }
  }
  return ids;
}

/** Resolve chat id for a focused HITL item (URL deep link). */
export function chatIdForHitl(item: HitlItem, chats: Chat[]): string | undefined {
  if (item.chatId && chats.some((chat) => chat.id === item.chatId)) {
    return item.chatId;
  }
  if (item.sessionId) {
    return chats.find((chat) => chat.sessionId === item.sessionId)?.id;
  }
  return undefined;
}
