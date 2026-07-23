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
