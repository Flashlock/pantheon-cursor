import type { StreamEvent } from "../types";

export type ChatTurn = {
  userMessage?: StreamEvent;
  thoughts: StreamEvent[];
  fileChanges: StreamEvent[];
  inline: StreamEvent[];
  assistantMessage?: StreamEvent;
  stop?: StreamEvent;
  error?: StreamEvent;
};

function payloadRecord(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined;
}

function extractPathFromPayload(payload: unknown): string | undefined {
  const record = payloadRecord(payload);
  if (!record) return undefined;
  for (const key of ["path", "file_path", "target_file", "filePath"]) {
    const value = record[key];
    if (typeof value === "string" && value.trim()) return value.trim();
  }
  return undefined;
}

function extractPathFromLocations(locations: unknown): string | undefined {
  if (!Array.isArray(locations)) return undefined;
  for (const item of locations) {
    const record = payloadRecord(item);
    const path = record?.path;
    if (typeof path === "string" && path.trim()) return path.trim();
  }
  return undefined;
}

function extractPathFromContent(content: unknown): string | undefined {
  const single = payloadRecord(content);
  if (single && typeof single.path === "string" && single.path.trim()) {
    return single.path.trim();
  }
  if (!Array.isArray(content)) return undefined;
  for (const item of content) {
    const record = payloadRecord(item);
    const path = record?.path;
    if (typeof path === "string" && path.trim()) return path.trim();
  }
  return undefined;
}

function sanitizePath(path: string | undefined): string | undefined {
  if (!path) return undefined;
  const trimmed = path.trim();
  if (!trimmed || trimmed.toLowerCase() === "unknown") return undefined;
  return trimmed;
}

function resolveEventPath(event: StreamEvent): string | undefined {
  const direct = sanitizePath(typeof event.path === "string" ? event.path : undefined);
  if (direct) return direct;
  const fromPayload = sanitizePath(
    extractPathFromPayload(event.input) ||
      extractPathFromPayload(event.output) ||
      extractPathFromContent(event.content),
  );
  if (fromPayload) return fromPayload;
  for (const raw of [event.input, event.output]) {
    if (typeof raw !== "string") continue;
    try {
      const parsed = JSON.parse(raw) as unknown;
      const path = sanitizePath(extractPathFromPayload(parsed));
      if (path) return path;
    } catch {
      /* not JSON */
    }
  }
  const raw = event.raw && typeof event.raw === "object" ? (event.raw as Record<string, unknown>) : undefined;
  return (
    sanitizePath(extractPathFromLocations(raw?.locations)) ||
    sanitizePath(extractPathFromContent(raw?.content)) ||
    undefined
  );
}

export function isFileEditEvent(event: StreamEvent): boolean {
  if (event.type === "file_change") return Boolean(resolveEventPath(event));
  if (event.type !== "tool_call" && event.type !== "tool_result") return false;
  return Boolean(resolveEventPath(event));
}

/** Real path only — never invents "unknown". Empty when path is missing. */
export function fileChangePath(event: StreamEvent): string {
  return resolveEventPath(event) || "";
}

export function fileChangePreview(event: StreamEvent): string | undefined {
  if (typeof event.preview === "string" && event.preview.trim()) return event.preview.trim();
  const raw = event.output ?? event.input ?? event.content;
  if (typeof raw === "string") {
    const lines = raw.split(/\r?\n/).slice(0, 12);
    return lines.join("\n").trim() || undefined;
  }
  const record = payloadRecord(raw);
  if (!record) return undefined;
  for (const key of ["content", "diff", "text", "preview"]) {
    const value = record[key];
    if (typeof value === "string" && value.trim()) {
      return value.split(/\r?\n/).slice(0, 12).join("\n").trim();
    }
  }
  return undefined;
}

export function normalizeUserMessageText(text: string | undefined): string {
  return (text || "").trim().replace(/\s+/g, " ");
}

export function shouldSkipDuplicateUserMessage(events: StreamEvent[], incoming: StreamEvent): boolean {
  if (incoming.type !== "message" || incoming.role !== "user") return false;
  const last = events.at(-1);
  if (last?.type !== "message" || last.role !== "user") return false;
  return normalizeUserMessageText(last.text) === normalizeUserMessageText(incoming.text);
}

function mergeAssistantMessages(current: StreamEvent | undefined, next: StreamEvent): StreamEvent {
  if (!current) return { ...next };
  return {
    ...current,
    text: `${current.text || ""}${next.text || ""}`,
  };
}

function createTurn(): ChatTurn {
  return { thoughts: [], fileChanges: [], inline: [] };
}

/** Stable list key for a turn: user id → first event id → index fallback. */
export function turnKey(turn: ChatTurn, index: number): string {
  if (turn.userMessage?.id) return String(turn.userMessage.id);
  for (const event of [
    ...turn.thoughts,
    ...turn.fileChanges,
    ...turn.inline,
    turn.assistantMessage,
    turn.stop,
    turn.error,
  ]) {
    if (event?.id) return String(event.id);
  }
  return `turn-${index}`;
}

export function groupTranscript(events: StreamEvent[]): ChatTurn[] {
  const turns: ChatTurn[] = [];
  let current = createTurn();

  const pushTurn = () => {
    if (
      current.userMessage ||
      current.thoughts.length ||
      current.fileChanges.length ||
      current.inline.length ||
      current.assistantMessage ||
      current.stop ||
      current.error
    ) {
      turns.push(current);
    }
    current = createTurn();
  };

  for (const event of events) {
    if (event.pantheonInternal) {
      continue;
    }
    if (event.type === "message" && event.role === "user") {
      if (current.userMessage || current.assistantMessage || current.thoughts.length || current.fileChanges.length) {
        pushTurn();
      }
      current.userMessage = event;
      continue;
    }

    if (event.type === "message" && event.role === "assistant") {
      current.assistantMessage = mergeAssistantMessages(current.assistantMessage, event);
      continue;
    }

    if (event.type === "thought") {
      current.thoughts.push(event);
      continue;
    }

    if (event.type === "file_change" || isFileEditEvent(event)) {
      // Pathless file_change must not become a fake card; backend should error instead.
      if (fileChangePath(event)) {
        current.fileChanges.push(event);
      }
      continue;
    }

    if (event.type === "tool_call" || event.type === "tool_result") {
      current.thoughts.push(event);
      continue;
    }

    // plan/todos ACP streams are not UI (impostor lists removed).
    if (event.type === "plan" || event.type === "todos" || event.type === "plan_card") {
      continue;
    }
    if (event.type === "plan_link") {
      current.inline.push(event);
      continue;
    }

    if (event.type === "stop") {
      current.stop = event;
      continue;
    }

    if (event.type === "error") {
      current.error = event;
      continue;
    }
  }

  pushTurn();
  return turns;
}

export function hasRenderableEvents(events: StreamEvent[]): boolean {
  return groupTranscript(events).length > 0;
}

export function thoughtsHeader(events: StreamEvent[]): string {
  const thought = events.find((event) => event.type === "thought");
  if (thought?.text?.trim()) {
    const line = thought.text.trim().split(/\r?\n/)[0];
    if (line) return line.length > 72 ? `${line.slice(0, 69)}…` : line;
  }
  const tool = events.find((event) => event.type === "tool_call" || event.type === "tool_result");
  if (tool) {
    const name = String(tool.name || tool.title || "").trim();
    if (name) return name;
  }
  return "Thoughts";
}
