import { describe, expect, it } from "vitest";

import { chatIdForHitl, chatIdsWithHitl, hitlForChat, hitlMatchesChat } from "./hitlScope";

describe("hitlScope", () => {
  const chats = [
    { id: "c1", sessionId: "s1", title: "One" },
    { id: "c2", sessionId: "s2", title: "Two" },
  ];

  it("matches by chatId or sessionId", () => {
    expect(hitlMatchesChat({ breakpointId: "b1", chatId: "c1" }, chats[0])).toBe(true);
    expect(hitlMatchesChat({ breakpointId: "b1", sessionId: "s2" }, chats[1])).toBe(true);
    expect(hitlMatchesChat({ breakpointId: "b1", sessionId: "s2" }, chats[0])).toBe(false);
  });

  it("returns the hitl for the active chat only", () => {
    const items = [
      { breakpointId: "b1", chatId: "c1" },
      { breakpointId: "b2", sessionId: "s2" },
    ];
    expect(hitlForChat(items, chats[1])?.breakpointId).toBe("b2");
    expect(hitlForChat(items, chats[0])?.breakpointId).toBe("b1");
  });

  it("prefers focused breakpoint from URL even when chat scope would miss", () => {
    const items = [
      { breakpointId: "b1", chatId: "c1" },
      { breakpointId: "plan-1", name: "Orphan plan" },
    ];
    expect(hitlForChat(items, chats[1], "plan-1")?.breakpointId).toBe("plan-1");
    // Unknown focus falls back to chat-scoped match.
    expect(hitlForChat(items, chats[0], "missing")?.breakpointId).toBe("b1");
    expect(hitlForChat(items, chats[0], "b1")?.breakpointId).toBe("b1");
  });

  it("resolves chat id for a focused hitl item", () => {
    expect(chatIdForHitl({ breakpointId: "b1", sessionId: "s2" }, chats)).toBe("c2");
    expect(chatIdForHitl({ breakpointId: "b1", chatId: "c1" }, chats)).toBe("c1");
    expect(chatIdForHitl({ breakpointId: "b1" }, chats)).toBeUndefined();
  });

  it("collects chat ids with pending hitl", () => {
    expect(
      [...chatIdsWithHitl([{ breakpointId: "b1", sessionId: "s2" }, { breakpointId: "b2", chatId: "c1" }], chats)].sort(),
    ).toEqual(["c1", "c2"]);
  });
});
