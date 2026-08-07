import { describe, expect, it } from "vitest";

import { externalValueAction } from "./externalValue";

describe("externalValueAction", () => {
  it("hydrates non-empty value into an empty editor", () => {
    expect(
      externalValueAction({ value: "hello", editorText: "", wasCleared: true }),
    ).toBe("hydrate");
  });

  it("does not fight live typing when editor already has text", () => {
    expect(
      externalValueAction({ value: "hello world", editorText: "hello", wasCleared: false }),
    ).toBe("noop");
  });

  it("clears when parent empties after send", () => {
    expect(
      externalValueAction({ value: "", editorText: "hello", wasCleared: false }),
    ).toBe("clear");
  });

  it("noops clear when already cleared", () => {
    expect(
      externalValueAction({ value: "", editorText: "", wasCleared: true }),
    ).toBe("noop");
  });

  it("noops empty value when editor is already empty", () => {
    expect(
      externalValueAction({ value: "", editorText: "", wasCleared: false }),
    ).toBe("noop");
  });
});
