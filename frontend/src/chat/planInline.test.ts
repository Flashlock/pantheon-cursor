import { describe, expect, it } from "vitest";

import { planOrTodosMarkdown } from "./planInline";

describe("planOrTodosMarkdown", () => {
  it("renders todo content as bullets without JSON", () => {
    const markdown = planOrTodosMarkdown({
      type: "todos",
      todos: [
        { content: "Bind sessionId", status: "pending", priority: "high" },
        { content: "Show plan panel" },
      ],
    });
    expect(markdown).toBe("- Bind sessionId\n- Show plan panel");
    expect(markdown).not.toContain("{");
    expect(markdown).not.toContain("pending");
  });

  it("renders plan entry content strings", () => {
    expect(
      planOrTodosMarkdown({
        type: "plan",
        plan: { entries: [{ content: "Step one" }, { content: "Step two" }] },
      }),
    ).toBe("- Step one\n- Step two");
  });

  it("returns empty when there is nothing readable", () => {
    expect(planOrTodosMarkdown({ type: "plan", plan: { entries: [] } })).toBe("");
  });
});
