import { beforeEach, describe, expect, it } from "vitest";

import { composerKeyFor, useComposerDraftStore } from "./composerDraftStore";

describe("composerKeyFor", () => {
  it("prefers chat id over draft session", () => {
    expect(composerKeyFor({ chatId: "c1", draftSessionId: "s1" })).toBe("c1");
  });

  it("uses draft session when no chat", () => {
    expect(composerKeyFor({ draftSessionId: "s1" })).toBe("draft:s1");
  });

  it("falls back to draft sentinel", () => {
    expect(composerKeyFor({})).toBe("draft");
  });
});

describe("useComposerDraftStore", () => {
  beforeEach(() => {
    useComposerDraftStore.setState({ draftsByKey: {} });
  });

  it("sets and reads drafts by key", () => {
    useComposerDraftStore.getState().setDraft("c1", "hello");
    expect(useComposerDraftStore.getState().draftsByKey.c1).toBe("hello");
  });

  it("isolates drafts across keys", () => {
    const { setDraft } = useComposerDraftStore.getState();
    setDraft("c1", "one");
    setDraft("c2", "two");
    expect(useComposerDraftStore.getState().draftsByKey).toEqual({ c1: "one", c2: "two" });
  });

  it("clears a single key", () => {
    const { setDraft, clearDraft } = useComposerDraftStore.getState();
    setDraft("c1", "one");
    setDraft("c2", "two");
    clearDraft("c1");
    expect(useComposerDraftStore.getState().draftsByKey).toEqual({ c2: "two" });
  });

  it("removes empty text instead of storing blanks", () => {
    const { setDraft } = useComposerDraftStore.getState();
    setDraft("c1", "typed");
    setDraft("c1", "");
    expect(useComposerDraftStore.getState().draftsByKey.c1).toBeUndefined();
  });

  it("clearDraft still clears after a successful send path", () => {
    const { setDraft, clearDraft } = useComposerDraftStore.getState();
    setDraft("c1", "ready to send");
    clearDraft("c1");
    expect(useComposerDraftStore.getState().draftsByKey.c1).toBeUndefined();
  });
});
