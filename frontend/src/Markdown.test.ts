import { describe, expect, it } from "vitest";

import { collectMentionPaths, fileLabel, linkMentions, MENTION_PATTERN } from "./mentions";

describe("mentions", () => {
  it("matches @ paths with and without file extensions", () => {
    const text = "See @agents/cursor/package.json and @README for details";
    const matches = [...text.matchAll(MENTION_PATTERN)].map((match) => match[1]);
    expect(matches).toEqual(["agents/cursor/package.json", "README"]);
  });

  it("uses basename labels without the @ prefix", () => {
    expect(fileLabel("agents/cursor/package.json")).toBe("package.json");
    const labels = fileLabel("src/App.tsx", ["src/App.tsx", "lib/App.tsx"]);
    expect(labels).toBe("src/App.tsx");
  });

  it("renders FileLink chips for linked paths", () => {
    const nodes = linkMentions("Check @agents/cursor/App.tsx", () => undefined);
    expect(nodes).toHaveLength(3);
    expect(JSON.stringify(nodes[1])).toContain("App.tsx");
    expect(JSON.stringify(nodes[1])).not.toContain("@");
  });
});
