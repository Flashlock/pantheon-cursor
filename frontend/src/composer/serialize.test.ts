import { describe, expect, it } from "vitest";

import { parsePromptToSegments, serializeSegments } from "./serialize";

describe("serialize", () => {
  it("serializes plain text", () => {
    expect(serializeSegments(parsePromptToSegments("hello world"))).toBe("hello world");
  });

  it("serializes mentions and roundtrips", () => {
    const text = "See @agents/cursor/App.tsx and @README";
    const segments = parsePromptToSegments(text);
    expect(segments).toEqual([
      { type: "text", text: "See " },
      { type: "mention", path: "agents/cursor/App.tsx" },
      { type: "text", text: " and " },
      { type: "mention", path: "README" },
    ]);
    expect(serializeSegments(segments)).toBe(text);
  });

  it("normalizes mention paths", () => {
    const segments = parsePromptToSegments("Check @.\\src\\foo.ts");
    expect(segments[1]).toEqual({ type: "mention", path: "src/foo.ts" });
  });
});
