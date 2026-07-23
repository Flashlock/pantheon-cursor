import type { StreamEvent } from "../types";

const FILE_TOOL_PATTERN = /edit|write|replace|patch|apply|str_replace/i;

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

function toolName(event: StreamEvent): string {
  return String(event.name || event.title || "");
}

export function isFileEditEvent(event: StreamEvent): boolean {
  if (event.type === "file_change") return true;
  if (event.type !== "tool_call" && event.type !== "tool_result") return false;
  if (FILE_TOOL_PATTERN.test(toolName(event))) return true;
  const path =
    extractPathFromPayload(event.input) ||
    extractPathFromPayload(event.output) ||
    extractPathFromPayload(event.content);
  if (path) return true;
  for (const raw of [event.input, event.output]) {
    if (typeof raw !== "string") continue;
    try {
      const parsed = JSON.parse(raw) as unknown;
      if (extractPathFromPayload(parsed)) return true;
    } catch {
      /* not JSON */
    }
  }
  return false;
}

export function fileChangePath(event: StreamEvent): string {
  if (typeof event.path === "string" && event.path.trim()) return event.path.trim();
  const fromPayload =
    extractPathFromPayload(event.input) ||
    extractPathFromPayload(event.output) ||
    extractPathFromPayload(event.content);
  return fromPayload || "unknown";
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
      current.fileChanges.push(event);
      continue;
    }

    if (event.type === "tool_call" || event.type === "tool_result") {
      current.thoughts.push(event);
      continue;
    }

    if (event.type === "plan" || event.type === "todos") {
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
  if (tool) return toolName(tool) || "Thoughts";
  return "Thoughts";
}
