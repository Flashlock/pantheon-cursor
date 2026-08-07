import { describe, expect, it } from "vitest";

import type { StreamEvent } from "../types";
import { applyStreamReplay } from "./applyStreamReplay";

describe("applyStreamReplay", () => {
  it("replaces cached transcript with equal-richness replay (prevents assistant double-append)", () => {
    const existing: StreamEvent[] = [
      { type: "message", role: "user", text: "hi" },
      { type: "message", role: "assistant", text: "Hello" },
    ];
    const replay: StreamEvent[] = [
      { type: "message", role: "user", text: "hi" },
      { type: "message", role: "assistant", text: "Hello" },
    ];
    expect(applyStreamReplay(existing, replay)).toEqual(replay);
  });

  it("keeps optimistic trailing user message absent from richer replay", () => {
    const existing: StreamEvent[] = [{ type: "message", role: "user", text: "new prompt" }];
    const replay: StreamEvent[] = [
      { type: "message", role: "user", text: "older" },
      { type: "message", role: "assistant", text: "ok" },
    ];
    expect(applyStreamReplay(existing, replay)).toEqual([...replay, existing[0]]);
  });

  it("does not duplicate optimistic user already present in replay", () => {
    const existing: StreamEvent[] = [{ type: "message", role: "user", text: "  hello  " }];
    const replay: StreamEvent[] = [
      { type: "message", role: "user", text: "hello" },
      { type: "message", role: "assistant", text: "world" },
    ];
    expect(applyStreamReplay(existing, replay)).toEqual(replay);
  });

  it("keeps optimistic user when REST transcript is empty", () => {
    const existing: StreamEvent[] = [
      { type: "message", role: "user", text: "first draft send", id: "client-1" },
    ];
    expect(applyStreamReplay(existing, [])).toEqual(existing);
  });

  it("does not shrink a long local transcript with a sparse replay", () => {
    const existing: StreamEvent[] = [
      { type: "message", role: "user", text: "first" },
      { type: "message", role: "assistant", text: "one" },
      { type: "message", role: "user", text: "second" },
      { type: "message", role: "assistant", text: "two" },
      { type: "message", role: "user", text: "third" },
    ];
    const replay: StreamEvent[] = [
      { type: "message", role: "user", text: "first" },
      { type: "message", role: "assistant", text: "one" },
    ];
    expect(applyStreamReplay(existing, replay)).toEqual(existing);
  });

  it("allows a richer Cursor replay to replace a shorter local mirror", () => {
    const existing: StreamEvent[] = [
      { type: "message", role: "user", text: "first" },
      { type: "message", role: "assistant", text: "partial" },
    ];
    const replay: StreamEvent[] = [
      { type: "message", role: "user", text: "first" },
      { type: "message", role: "assistant", text: "partial" },
      { type: "message", role: "user", text: "second" },
      { type: "message", role: "assistant", text: "full" },
    ];
    expect(applyStreamReplay(existing, replay)).toEqual(replay);
  });
});
