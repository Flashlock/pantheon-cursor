/** Helpers for turn-scoped chat SSE (at most one stream per chat). */

export function isTerminalStreamEvent(type: string | undefined): boolean {
  return type === "stop" || type === "error";
}
