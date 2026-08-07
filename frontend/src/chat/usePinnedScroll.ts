import { useCallback, useRef, useState } from "react";
import type { VirtuosoHandle } from "react-virtuoso";

export const NEAR_BOTTOM_PX = 80;

export type ScrollMetrics = {
  scrollHeight: number;
  scrollTop: number;
  clientHeight: number;
};

export function isNearBottom(metrics: ScrollMetrics, threshold = NEAR_BOTTOM_PX): boolean {
  return metrics.scrollHeight - metrics.scrollTop - metrics.clientHeight < threshold;
}

/**
 * User-scroll pin sample. Returns next pinned state, or null to leave pin unchanged
 * (programmatic settle — layout/app scroll must not invent user scroll-away).
 */
export function pinFromUserScroll(options: {
  programmatic: boolean;
  nearBottom: boolean;
}): boolean | null {
  if (options.programmatic) return null;
  return options.nearBottom;
}

/**
 * Sentinel pin sample.
 * - Intersecting → pin (user returned to bottom).
 * - Not intersecting while already pinned → ignore (content growth; user-scroll handler unpins).
 * - Not intersecting while unpinned → stay unpinned.
 * - Programmatic settle → ignore.
 */
export function pinFromSentinel(options: {
  programmatic: boolean;
  isIntersecting: boolean;
  pinned: boolean;
}): boolean | null {
  if (options.programmatic) return null;
  if (options.isIntersecting) return true;
  if (options.pinned) return null;
  return false;
}

/** When pinned, grow in content height should keep the viewport snapped to bottom. */
export function shouldFollowPinOnResize(options: {
  pinned: boolean;
  prevHeight: number;
  nextHeight: number;
}): boolean {
  return options.pinned && options.nextHeight > options.prevHeight;
}

/** Map Virtuoso at-bottom samples onto pin state (null = leave unchanged). */
export function pinFromAtBottom(options: {
  atBottom: boolean;
  pinned: boolean;
}): boolean | null {
  if (options.atBottom) return true;
  if (options.pinned) return false;
  return null;
}

/** followOutput scaler: stick to bottom only while pinned. */
export function followOutputWhenPinned(pinned: boolean): "auto" | false {
  return pinned ? "auto" : false;
}

/**
 * Pin + scroll-to-bottom for a Virtuoso-owned chat scroller.
 * DOM sentinel / ResizeObserver are not used — Virtuoso followOutput + atBottomStateChange own follow.
 */
export function usePinnedScroll(itemCount: number) {
  const virtuosoRef = useRef<VirtuosoHandle>(null);
  const pinnedRef = useRef(true);
  const itemCountRef = useRef(itemCount);
  itemCountRef.current = itemCount;
  const [isPinned, setIsPinned] = useState(true);

  const applyPin = useCallback((next: boolean) => {
    pinnedRef.current = next;
    setIsPinned(next);
  }, []);

  const scrollToBottom = useCallback(
    (opts?: { force?: boolean; behavior?: ScrollBehavior }) => {
      const force = opts?.force ?? false;
      if (!force && !pinnedRef.current) return;

      const index = itemCountRef.current - 1;
      if (index < 0) return;

      if (force) {
        applyPin(true);
      }

      virtuosoRef.current?.scrollToIndex({
        index,
        align: "end",
        behavior: opts?.behavior === "smooth" ? "smooth" : "auto",
      });
    },
    [applyPin],
  );

  const onAtBottomStateChange = useCallback(
    (atBottom: boolean) => {
      const next = pinFromAtBottom({ atBottom, pinned: pinnedRef.current });
      if (next === null) return;
      applyPin(next);
    },
    [applyPin],
  );

  const followOutput = useCallback(() => followOutputWhenPinned(pinnedRef.current), []);

  return {
    virtuosoRef,
    isPinned,
    scrollToBottom,
    onAtBottomStateChange,
    followOutput,
  };
}
