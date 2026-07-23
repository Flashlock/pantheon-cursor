import { describe, expect, it } from "vitest";

import { parentDirectory } from "../composer/hotkeys";

describe("useSidebarListNavigation helpers", () => {
  it("returns parent directory path", () => {
    expect(parentDirectory("src/components")).toBe("src");
    expect(parentDirectory("src")).toBe("");
    expect(parentDirectory("")).toBe("");
    expect(parentDirectory("./src/app/")).toBe("src");
  });
});
