import { describe, expect, it } from "vitest";

import { initialPlanExpanded } from "./planExpand";

describe("planExpand", () => {
  it("starts collapsed on chat enter", () => {
    expect(initialPlanExpanded()).toBe(false);
  });
});
