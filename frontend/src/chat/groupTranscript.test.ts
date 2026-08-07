import { describe, expect, it } from "vitest";

import {
  fileChangePath,
  groupTranscript,
  hasRenderableEvents,
  isFileEditEvent,
  shouldSkipDuplicateUserMessage,
  thoughtsHeader,
  turnKey,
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

  it("does not invent unknown paths or pathless file cards", () => {
    const pathlessEdit: StreamEvent = {
      type: "tool_call",
      name: "Write",
      input: {},
    };
    expect(isFileEditEvent(pathlessEdit)).toBe(false);
    expect(fileChangePath(pathlessEdit)).toBe("");
    expect(fileChangePath({ type: "file_change", path: "unknown" })).toBe("");
    const turns = groupTranscript([
      { type: "message", role: "user", text: "Edit" },
      { type: "file_change", path: "" },
      pathlessEdit,
      {
        type: "error",
        content: "Edit tool 'Write' finished without a file path (missing path in rawInput, locations, and content)",
      },
    ]);
    expect(turns[0].fileChanges).toHaveLength(0);
    expect(turns[0].error?.type).toBe("error");
  });

  it("drops plan/todos impostors and keeps plan_link inline", () => {
    const events: StreamEvent[] = [
      { type: "message", role: "user", text: "Plan this" },
      { type: "plan", plan: { steps: [] } },
      { type: "todos", todos: [{ id: "1" }] },
      {
        type: "plan_link",
        name: "Ship",
        planUri: "C:/Users/me/.cursor/plans/ship_abcd1234.plan.md",
      },
    ];
    const turns = groupTranscript(events);
    expect(turns[0].inline).toHaveLength(1);
    expect(turns[0].inline[0]?.type).toBe("plan_link");
  });

  it("hides pantheonInternal recover chatter but keeps plan_link", () => {
    const events: StreamEvent[] = [
      { type: "message", role: "user", text: "Make a plan" },
      { type: "message", role: "assistant", text: "I made a plan." },
      {
        type: "message",
        role: "user",
        text: "Reply with only the path",
        pantheonInternal: true,
      },
      {
        type: "message",
        role: "assistant",
        text: ".cursor/plans/Z4 Phase 1-abcd1234.plan.md",
        pantheonInternal: true,
      },
      {
        type: "plan_link",
        name: "Z4 Phase 1",
        planUri: "/tmp/ws/.cursor/plans/Z4 Phase 1-abcd1234.plan.md",
      },
    ];
    const turns = groupTranscript(events);
    expect(turns).toHaveLength(1);
    expect(turns[0].userMessage?.text).toBe("Make a plan");
    expect(turns[0].assistantMessage?.text).toBe("I made a plan.");
    expect(turns[0].inline).toHaveLength(1);
    expect(turns[0].inline[0]?.type).toBe("plan_link");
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

  it("prefers user message id for turnKey, then first event id, then index", () => {
    expect(
      turnKey(
        {
          userMessage: { type: "message", role: "user", id: "user-1", text: "hi" },
          thoughts: [{ type: "thought", id: "thought-1", text: "t" }],
          fileChanges: [],
          inline: [],
        },
        0,
      ),
    ).toBe("user-1");
    expect(
      turnKey(
        {
          thoughts: [{ type: "thought", id: "thought-9", text: "t" }],
          fileChanges: [],
          inline: [],
          assistantMessage: { type: "message", role: "assistant", id: "asst-1", text: "ok" },
        },
        2,
      ),
    ).toBe("thought-9");
    expect(turnKey({ thoughts: [], fileChanges: [], inline: [] }, 3)).toBe("turn-3");
  });
});
