import { describe, expect, it } from "vitest";

import { eventsForChatTransition } from "./eventsTransition";

describe("eventsForChatTransition", () => {
  it("preserves optimistic events for a new chat id", () => {
    const seeded = {
      c1: [{ type: "message", role: "user" as const, text: "hello", id: "u1" }],
    };
    expect(eventsForChatTransition(seeded, "c1")).toBe(seeded);
  });

  it("initializes empty only when absent", () => {
    expect(eventsForChatTransition({}, "c1")).toEqual({ c1: [] });
  });
});
