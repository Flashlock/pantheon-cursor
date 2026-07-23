import { describe, expect, it } from "vitest";

import type { StreamEvent } from "../types";
import { applyStreamReplay } from "./applyStreamReplay";

describe("applyStreamReplay", () => {
  it("replaces cached transcript with replay (prevents assistant double-append)", () => {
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

  it("keeps optimistic trailing user message absent from replay", () => {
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
});
