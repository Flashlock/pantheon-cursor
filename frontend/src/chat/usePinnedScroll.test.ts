import { describe, expect, it } from "vitest";

import {
  followOutputWhenPinned,
  isNearBottom,
  NEAR_BOTTOM_PX,
  pinFromAtBottom,
  pinFromSentinel,
  pinFromUserScroll,
  shouldFollowPinOnResize,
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

  it("user scroll away unpins; return to bottom pins", () => {
    expect(pinFromUserScroll({ programmatic: false, nearBottom: false })).toBe(false);
    expect(pinFromUserScroll({ programmatic: false, nearBottom: true })).toBe(true);
  });

  it("ignores user-scroll samples during programmatic settle", () => {
    expect(pinFromUserScroll({ programmatic: true, nearBottom: false })).toBeNull();
    expect(pinFromUserScroll({ programmatic: true, nearBottom: true })).toBeNull();
  });

  it("sentinel pins when intersecting", () => {
    expect(
      pinFromSentinel({ programmatic: false, isIntersecting: true, pinned: false }),
    ).toBe(true);
    expect(
      pinFromSentinel({ programmatic: false, isIntersecting: true, pinned: true }),
    ).toBe(true);
  });

  it("sentinel does not unpin while already pinned (growth, not user scroll)", () => {
    expect(
      pinFromSentinel({ programmatic: false, isIntersecting: false, pinned: true }),
    ).toBeNull();
  });

  it("sentinel stays unpinned when already unpinned and not intersecting", () => {
    expect(
      pinFromSentinel({ programmatic: false, isIntersecting: false, pinned: false }),
    ).toBe(false);
  });

  it("ignores sentinel during programmatic settle", () => {
    expect(
      pinFromSentinel({ programmatic: true, isIntersecting: false, pinned: true }),
    ).toBeNull();
    expect(
      pinFromSentinel({ programmatic: true, isIntersecting: true, pinned: false }),
    ).toBeNull();
  });

  it("follows height growth only while pinned", () => {
    expect(
      shouldFollowPinOnResize({ pinned: true, prevHeight: 400, nextHeight: 520 }),
    ).toBe(true);
    expect(
      shouldFollowPinOnResize({ pinned: false, prevHeight: 400, nextHeight: 520 }),
    ).toBe(false);
    expect(
      shouldFollowPinOnResize({ pinned: true, prevHeight: 520, nextHeight: 520 }),
    ).toBe(false);
    expect(
      shouldFollowPinOnResize({ pinned: true, prevHeight: 520, nextHeight: 480 }),
    ).toBe(false);
  });

  it("maps Virtuoso at-bottom samples to pin state", () => {
    expect(pinFromAtBottom({ atBottom: true, pinned: false })).toBe(true);
    expect(pinFromAtBottom({ atBottom: true, pinned: true })).toBe(true);
    expect(pinFromAtBottom({ atBottom: false, pinned: true })).toBe(false);
    expect(pinFromAtBottom({ atBottom: false, pinned: false })).toBeNull();
  });

  it("followOutput sticks only while pinned", () => {
    expect(followOutputWhenPinned(true)).toBe("auto");
    expect(followOutputWhenPinned(false)).toBe(false);
  });
});
