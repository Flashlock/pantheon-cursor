import { describe, expect, it } from "vitest";

import {
  fileChangePath,
  groupTranscript,
  hasRenderableEvents,
  isFileEditEvent,
  shouldSkipDuplicateUserMessage,
  thoughtsHeader,
} from "./groupTranscript";
import type { StreamEvent } from "../types";

describe("groupTranscript", () => {
  it("groups events into turns on user messages", () => {
    const events: StreamEvent[] = [
      { type: "message", role: "user", text: "Hello" },
      { type: "thought", text: "Thinking" },
      { type: "message", role: "assistant", text: "Hi" },
      { type: "message", role: "user", text: "Again" },
      { type: "message", role: "assistant", text: "Sure" },
    ];
    const turns = groupTranscript(events);
    expect(turns).toHaveLength(2);
    expect(turns[0].userMessage?.text).toBe("Hello");
    expect(turns[0].thoughts).toHaveLength(1);
    expect(turns[0].assistantMessage?.text).toBe("Hi");
    expect(turns[1].userMessage?.text).toBe("Again");
  });

  it("classifies file edits separately from thoughts", () => {
    const events: StreamEvent[] = [
      { type: "message", role: "user", text: "Edit file" },
      { type: "tool_call", name: "str_replace", input: { path: "src/App.tsx" } },
      { type: "thought", text: "Done editing" },
    ];
    const turns = groupTranscript(events);
    expect(turns[0].fileChanges).toHaveLength(1);
    expect(turns[0].thoughts).toHaveLength(1);
    expect(isFileEditEvent(events[1]!)).toBe(true);
    expect(fileChangePath(events[1]!)).toBe("src/App.tsx");
  });

  it("keeps plan and todos inline", () => {
    const events: StreamEvent[] = [
      { type: "message", role: "user", text: "Plan this" },
      { type: "plan", plan: { steps: [] } },
      { type: "todos", todos: [{ id: "1" }] },
    ];
    const turns = groupTranscript(events);
    expect(turns[0].inline).toHaveLength(2);
  });

  it("dedupes optimistic user messages from server replay", () => {
    const events: StreamEvent[] = [{ type: "message", role: "user", text: "  hello  " }];
    expect(
      shouldSkipDuplicateUserMessage(events, { type: "message", role: "user", text: "hello" }),
    ).toBe(true);
    expect(
      shouldSkipDuplicateUserMessage(events, { type: "message", role: "user", text: "other" }),
    ).toBe(false);
  });

  it("reports renderable events only when a turn exists", () => {
    expect(hasRenderableEvents([])).toBe(false);
    expect(
      hasRenderableEvents([
        { type: "unknown", content: "acp booted" },
        { type: "status", content: "ready" } as StreamEvent,
      ]),
    ).toBe(false);
    expect(hasRenderableEvents([{ type: "message", role: "user", text: "hi" }])).toBe(true);
    expect(hasRenderableEvents([{ type: "message", role: "assistant", text: "hello" }])).toBe(true);
  });

  it("builds thoughts header from first thought or tool", () => {
    expect(thoughtsHeader([{ type: "thought", text: "Checking imports\nnext line" }])).toBe(
      "Checking imports",
    );
    expect(thoughtsHeader([{ type: "tool_call", name: "grep" }])).toBe("grep");
    expect(thoughtsHeader([])).toBe("Thoughts");
  });
});
