import { describe, expect, it } from "vitest";

import { applyStreamReplay } from "./applyStreamReplay";
import { isTerminalStreamEvent } from "./turnStream";
import type { StreamEvent } from "../types";

describe("turn stream protocol helpers", () => {
  it("treats only stop and error as terminal", () => {
    expect(isTerminalStreamEvent("stop")).toBe(true);
    expect(isTerminalStreamEvent("error")).toBe(true);
    expect(isTerminalStreamEvent("hitl")).toBe(false);
    expect(isTerminalStreamEvent("ping")).toBe(false);
    expect(isTerminalStreamEvent("message")).toBe(false);
  });

  it("merges transcript and replay gap without duplicating the same user message", () => {
    const transcript: StreamEvent[] = [
      { type: "message", role: "user", text: "hello" },
      { type: "message", role: "assistant", text: "partial" },
    ];
    const optimistic: StreamEvent[] = [
      ...transcript,
      { type: "message", role: "user", text: "hello" },
    ];
    // Stream replay overlaps transcript + adds live continuation.
    const replay: StreamEvent[] = [
      { type: "message", role: "user", text: "hello" },
      { type: "message", role: "assistant", text: "partial" },
      { type: "message", role: "assistant", text: " more" },
    ];
    const merged = applyStreamReplay(optimistic, replay);
    const users = merged.filter((e) => e.type === "message" && e.role === "user");
    expect(users).toHaveLength(1);
    expect(merged.at(-1)).toMatchObject({ type: "message", role: "assistant", text: " more" });
  });
});
