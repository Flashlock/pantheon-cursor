import { describe, expect, it } from "vitest";

import {
  isCursorPlanPath,
  isOutsideWorkspacePlanPath,
  parsePlanMarkdown,
} from "./planParse";

const SAMPLE = `<!-- 87162d26-0b19-4fd8-8547-fb04e6a7f586 -->
---
todos:
  - id: "pantheon-skeleton"
    content: "manifest.json, OpenAPI"
    status: pending
isProject: false
---
# Z4 Phase 1

Do the work.
`;

describe("planParse", () => {
  it("detects plan paths", () => {
    expect(isCursorPlanPath("foo.plan.md")).toBe(true);
    expect(isOutsideWorkspacePlanPath("C:/Users/me/.cursor/plans/x_abcd1234.plan.md")).toBe(true);
    expect(isOutsideWorkspacePlanPath("src/readme.md")).toBe(false);
  });

  it("parses session todos and body", () => {
    const parsed = parsePlanMarkdown(SAMPLE);
    expect(parsed.sessionId).toBe("87162d26-0b19-4fd8-8547-fb04e6a7f586");
    expect(parsed.name).toBe("Z4 Phase 1");
    expect(parsed.body).toContain("Do the work");
    expect(parsed.todos[0]).toMatchObject({
      id: "pantheon-skeleton",
      content: "manifest.json, OpenAPI",
      status: "pending",
    });
  });
});
