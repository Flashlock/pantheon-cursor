import type { Chat, HitlItem } from "../types";

export function hitlMatchesChat(item: HitlItem, chat?: Chat): boolean {
  if (!chat) return false;
  if (item.chatId && item.chatId === chat.id) return true;
  if (item.sessionId && chat.sessionId && item.sessionId === chat.sessionId) return true;
  return false;
}

export function hitlForChat(items: HitlItem[], chat?: Chat): HitlItem | undefined {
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
