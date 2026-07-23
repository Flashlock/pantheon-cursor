export const DEFAULT_CHAT_TITLE = "New chat";
export const CHAT_TITLE_MAX_LEN = 60;

export function isDefaultChatTitle(title?: string | null): boolean {
  return !title || title.trim().toLowerCase() === DEFAULT_CHAT_TITLE.toLowerCase();
}

export function titleFromPrompt(text: string, maxLen = CHAT_TITLE_MAX_LEN): string {
  const line = text.trim().replace(/\s+/g, " ");
  if (!line) return DEFAULT_CHAT_TITLE;
  if (line.length <= maxLen) return line;
  return `${line.slice(0, maxLen - 1).trimEnd()}…`;
}
