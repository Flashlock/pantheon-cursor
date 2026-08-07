import { describe, expect, it } from "vitest";

import { nextActiveChatId, shouldAutoStartDraft } from "./nextActiveChatId";

describe("nextActiveChatId", () => {
  it("preserves draft mode when current is undefined", () => {
    expect(
      nextActiveChatId({
        current: undefined,
        chatIds: ["c1", "c2"],
        draftSessionId: "draft-1",
      }),
    ).toBeUndefined();
  });

  it("selects the first chat when there is no draft", () => {
    expect(
      nextActiveChatId({
        current: undefined,
        chatIds: ["c1", "c2"],
        draftSessionId: undefined,
      }),
    ).toBe("c1");
  });

  it("keeps the current chat when it is still in the list", () => {
    expect(
      nextActiveChatId({
        current: "c2",
        chatIds: ["c1", "c2"],
        draftSessionId: "draft-1",
      }),
    ).toBe("c2");
  });

  it("falls back when current is missing and there is no draft", () => {
    expect(
      nextActiveChatId({
        current: "gone",
        chatIds: ["c1"],
        draftSessionId: undefined,
      }),
    ).toBe("c1");
    expect(
      nextActiveChatId({
        current: "gone",
        chatIds: [],
        draftSessionId: undefined,
      }),
    ).toBeUndefined();
  });

  it("stays in draft mode when current is missing but a draft is active", () => {
    expect(
      nextActiveChatId({
        current: "gone",
        chatIds: ["c1"],
        draftSessionId: "draft-1",
      }),
    ).toBeUndefined();
  });
});

describe("shouldAutoStartDraft", () => {
  it("starts a draft only when there are zero chats and nothing else pending", () => {
    expect(
      shouldAutoStartDraft({
        chatLoading: false,
        chatCount: 0,
        draftSessionId: undefined,
        draftCreating: false,
      }),
    ).toBe(true);
  });

  it("does not start a draft when chats already exist", () => {
    expect(
      shouldAutoStartDraft({
        chatLoading: false,
        chatCount: 2,
        draftSessionId: undefined,
        draftCreating: false,
      }),
    ).toBe(false);
  });

  it("does not start while loading, drafting, or creating", () => {
    expect(
      shouldAutoStartDraft({
        chatLoading: true,
        chatCount: 0,
        draftSessionId: undefined,
      }),
    ).toBe(false);
    expect(
      shouldAutoStartDraft({
        chatLoading: false,
        chatCount: 0,
        draftSessionId: "draft-1",
      }),
    ).toBe(false);
    expect(
      shouldAutoStartDraft({
        chatLoading: false,
        chatCount: 0,
        draftCreating: true,
      }),
    ).toBe(false);
  });
});
