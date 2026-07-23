function asRecord(value: unknown): Record<string, unknown> | undefined {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined;
}

export function toolCallFromHitlPayload(payload: Record<string, unknown> | undefined): Record<string, unknown> | undefined {
  if (!payload) return undefined;
  const nested = asRecord(payload.params);
  const direct = asRecord(payload.toolCall) || asRecord(payload.tool_call);
  if (direct) return direct;
  if (!nested) return undefined;
  return asRecord(nested.toolCall) || asRecord(nested.tool_call);
}

export function hitlMessageFromToolCall(toolCall: Record<string, unknown> | undefined): string {
  if (!toolCall) return "";
  const title = toolCall.title || toolCall.kind || toolCall.name;
  const raw = asRecord(toolCall.rawInput) || asRecord(toolCall.input) || {};
  const path = raw.path || raw.target_file || raw.filePath || raw.file_path;
  const command = raw.command || raw.cmd;
  const detail = path || command;
  return [title, detail].filter((part) => typeof part === "string" && part.trim()).join(" — ");
}

export function resolveHitlMessage(
  eventMessage: unknown,
  payload: Record<string, unknown> | undefined,
): string {
  const direct = String(eventMessage || payload?.message || payload?.summary || "").trim();
  if (direct) return direct;
  return hitlMessageFromToolCall(toolCallFromHitlPayload(payload));
}

export function hitlToolDetail(toolCall: Record<string, unknown> | undefined): string {
  if (!toolCall) return "";
  const kind = typeof toolCall.kind === "string" ? toolCall.kind : "";
  const title = typeof toolCall.title === "string" ? toolCall.title : typeof toolCall.name === "string" ? toolCall.name : "";
  const raw = asRecord(toolCall.rawInput) || asRecord(toolCall.input) || {};
  const path = raw.path || raw.target_file || raw.filePath || raw.file_path;
  const command = raw.command || raw.cmd;
  const parts = [kind || title, path || command].filter(
    (part) => typeof part === "string" && String(part).trim(),
  );
  return parts.map(String).join(" · ");
}
