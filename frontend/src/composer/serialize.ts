import { MENTION_PATTERN, normalizePath } from "../mentions";

export type PromptSegment =
  | { type: "text"; text: string }
  | { type: "mention"; path: string };

export function parsePromptToSegments(text: string): PromptSegment[] {
  const segments: PromptSegment[] = [];
  let cursor = 0;
  const pattern = new RegExp(MENTION_PATTERN.source, MENTION_PATTERN.flags);
  for (const match of text.matchAll(pattern)) {
    const index = match.index ?? 0;
    if (index > cursor) {
      segments.push({ type: "text", text: text.slice(cursor, index) });
    }
    segments.push({ type: "mention", path: normalizePath(match[1].trim()) });
    cursor = index + match[0].length;
  }
  if (cursor < text.length) {
    segments.push({ type: "text", text: text.slice(cursor) });
  }
  return segments;
}

export function serializeSegments(segments: PromptSegment[]): string {
  return segments
    .map((segment) => (segment.type === "mention" ? `@${segment.path}` : segment.text))
    .join("");
}

export function parsePromptToNodes(text: string): PromptSegment[] {
  if (!text) return [];
  return parsePromptToSegments(text);
}
