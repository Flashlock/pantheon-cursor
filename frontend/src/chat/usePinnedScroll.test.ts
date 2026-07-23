import { describe, expect, it } from "vitest";

import {
  isNearBottom,
  NEAR_BOTTOM_PX,
  pinnedFromSentinelIntersection,
} from "./usePinnedScroll";

describe("usePinnedScroll", () => {
  it("detects near bottom within threshold", () => {
    expect(
      isNearBottom({ scrollHeight: 1000, scrollTop: 900, clientHeight: 79 }, NEAR_BOTTOM_PX),
    ).toBe(true);
    expect(
      isNearBottom({ scrollHeight: 1000, scrollTop: 800, clientHeight: 100 }, NEAR_BOTTOM_PX),
    ).toBe(false);
  });

  it("treats flush bottom as pinned", () => {
    expect(isNearBottom({ scrollHeight: 500, scrollTop: 400, clientHeight: 100 })).toBe(true);
  });

  it("respects custom threshold", () => {
    expect(
      isNearBottom({ scrollHeight: 200, scrollTop: 130, clientHeight: 40 }, 20),
    ).toBe(false);
    expect(
      isNearBottom({ scrollHeight: 200, scrollTop: 165, clientHeight: 40 }, 20),
    ).toBe(true);
  });

  it("keeps unpin sticky until the bottom sentinel intersects again", () => {
    expect(pinnedFromSentinelIntersection(false)).toBe(false);
    expect(pinnedFromSentinelIntersection(true)).toBe(true);
  });
});
