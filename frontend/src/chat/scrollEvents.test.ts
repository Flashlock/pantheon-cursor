import { describe, expect, it } from "vitest";

import { eventsScrollFingerprint, shouldAutoScrollOnEvents } from "./scrollEvents";

describe("scrollEvents", () => {
  it("changes fingerprint when assistant text grows without new rows", () => {
    const first = eventsScrollFingerprint([{ type: "message", role: "assistant", text: "hi", id: "a" }]);
    const second = eventsScrollFingerprint([{ type: "message", role: "assistant", text: "hi there", id: "a" }]);
    expect(first).not.toBe(second);
  });

  it("auto-scrolls only when pinned and fingerprint changes", () => {
    const prev = eventsScrollFingerprint([{ type: "message", role: "user" as const, text: "a", id: "1" }]);
    const next = [
      { type: "message", role: "user" as const, text: "a", id: "1" },
      { type: "message", role: "assistant" as const, text: "b", id: "2" },
    ];
    expect(shouldAutoScrollOnEvents(prev, next, true)).toBe(true);
    expect(shouldAutoScrollOnEvents(prev, next, false)).toBe(false);
    expect(shouldAutoScrollOnEvents("", next, true)).toBe(false);
  });
});
