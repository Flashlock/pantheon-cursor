import { create } from "zustand";

export type ComposerKeyInput = {
  chatId?: string | null;
  draftSessionId?: string | null;
};

/** Stable key for composer draft text across ChatOverlay remounts. */
export function composerKeyFor({ chatId, draftSessionId }: ComposerKeyInput): string {
  if (chatId) return chatId;
  if (draftSessionId) return `draft:${draftSessionId}`;
  return "draft";
}

type ComposerDraftState = {
  draftsByKey: Record<string, string>;
  setDraft: (key: string, text: string) => void;
  clearDraft: (key: string) => void;
};

export const useComposerDraftStore = create<ComposerDraftState>((set) => ({
  draftsByKey: {},
  setDraft: (key, text) =>
    set((state) => {
      if (!key) return state;
      if (text === "") {
        if (!(key in state.draftsByKey)) return state;
        const { [key]: _removed, ...rest } = state.draftsByKey;
        return { draftsByKey: rest };
      }
      if (state.draftsByKey[key] === text) return state;
      return { draftsByKey: { ...state.draftsByKey, [key]: text } };
    }),
  clearDraft: (key) =>
    set((state) => {
      if (!key || !(key in state.draftsByKey)) return state;
      const { [key]: _removed, ...rest } = state.draftsByKey;
      return { draftsByKey: rest };
    }),
}));
