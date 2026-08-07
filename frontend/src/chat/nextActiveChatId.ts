/** Choose which chat stays selected after a chat-list refresh. */
export function nextActiveChatId({
  current,
  chatIds,
  draftSessionId,
}: {
  current?: string;
  chatIds: string[];
  draftSessionId?: string | null;
}): string | undefined {
  if (current && chatIds.includes(current)) return current;
  // Any active draft means new-chat mode: never steal focus onto a list entry.
  if (draftSessionId) return undefined;
  return chatIds[0];
}

/** Auto-open a blank draft only when the instance has no chats at all. */
export function shouldAutoStartDraft({
  chatLoading,
  chatCount,
  draftSessionId,
  draftCreating = false,
}: {
  chatLoading: boolean;
  chatCount: number;
  draftSessionId?: string | null;
  draftCreating?: boolean;
}): boolean {
  if (chatLoading || draftSessionId || draftCreating) return false;
  return chatCount === 0;
}
