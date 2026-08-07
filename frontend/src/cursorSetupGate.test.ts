import { describe, expect, it } from "vitest";
import { isCursorSetupReady } from "./cursorSetupGate";

describe("isCursorSetupReady", () => {
  it("blocks until runtime and auth are ready", () => {
    expect(isCursorSetupReady(null)).toBe(false);
    expect(isCursorSetupReady({ runtime: "missing", auth: "needed" })).toBe(false);
    expect(isCursorSetupReady({ runtime: "ready", auth: "needed" })).toBe(false);
    expect(isCursorSetupReady({ runtime: "ready", auth: "ready" })).toBe(true);
  });
});
