import { describe, expect, it } from "vitest";

import {
  normalizePlanTodos,
  planEventKey,
  upsertPlanRecord,
} from "./planStatus";

describe("planEventKey", () => {
  it("keys by planUri when present", () => {
    expect(planEventKey({ planUri: "/tmp/a_12345678.plan.md", name: "A" })).toBe(
      "/tmp/a_12345678.plan.md",
    );
  });
});

describe("upsertPlanRecord", () => {
  it("merges patches and preserves status unless updated", () => {
    let store = upsertPlanRecord({}, "/tmp/a.plan.md", { name: "A", status: "open" });
    store = upsertPlanRecord(store, "/tmp/a.plan.md", { overview: "v2" });
    expect(store["/tmp/a.plan.md"]?.status).toBe("open");
    store = upsertPlanRecord(store, "/tmp/a.plan.md", { status: "building" });
    expect(store["/tmp/a.plan.md"]?.status).toBe("building");
    store = upsertPlanRecord(store, "/tmp/a.plan.md", { status: "built" });
    expect(store["/tmp/a.plan.md"]).toMatchObject({ name: "A", overview: "v2", status: "built" });
  });

  it("merges todos onto the plan record", () => {
    let store = upsertPlanRecord({}, "/tmp/a.plan.md", {
      name: "A",
      todos: [{ id: "1", content: "One", status: "pending" }],
    });
    store = upsertPlanRecord(store, "/tmp/a.plan.md", {
      todos: [{ id: "1", content: "One", status: "completed" }],
    });
    expect(store["/tmp/a.plan.md"]?.todos).toEqual([
      { id: "1", content: "One", status: "completed" },
    ]);
  });
});

describe("normalizePlanTodos", () => {
  it("keeps id content status", () => {
    expect(
      normalizePlanTodos([
        { id: "t1", content: "Scaffold", status: "pending" },
        { title: "Legacy", status: "in_progress" },
      ]),
    ).toEqual([
      { id: "t1", content: "Scaffold", status: "pending" },
      { content: "Legacy", status: "in_progress" },
    ]);
  });

  it("returns undefined for empty", () => {
    expect(normalizePlanTodos([])).toBeUndefined();
    expect(normalizePlanTodos(null)).toBeUndefined();
  });
});
