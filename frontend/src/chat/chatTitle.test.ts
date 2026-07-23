import { describe, expect, it } from "vitest";

import { isDefaultChatTitle, titleFromPrompt } from "./chatTitle";

describe("chatTitle", () => {
  it("builds titles from the first prompt", () => {
    expect(titleFromPrompt("  What about README?  ")).toBe("What about README?");
    expect(titleFromPrompt("x".repeat(80)).endsWith("…")).toBe(true);
  });

  it("detects default titles", () => {
    expect(isDefaultChatTitle("New chat")).toBe(true);
    expect(isDefaultChatTitle("Named")).toBe(false);
  });
});
