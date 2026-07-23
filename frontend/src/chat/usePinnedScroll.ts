import { useCallback, useEffect, useRef, useState } from "react";

export const NEAR_BOTTOM_PX = 80;

export type ScrollMetrics = {
  scrollHeight: number;
  scrollTop: number;
  clientHeight: number;
};

export function isNearBottom(metrics: ScrollMetrics, threshold = NEAR_BOTTOM_PX): boolean {
  return metrics.scrollHeight - metrics.scrollTop - metrics.clientHeight < threshold;
}

/** Sentinel left the viewport: stay unpinned until it intersects again (ignore near-bottom clamp). */
export function pinnedFromSentinelIntersection(isIntersecting: boolean): boolean {
  return isIntersecting;
}

export function usePinnedScroll() {
  const containerRef = useRef<HTMLDivElement>(null);
  const bottomSentinelRef = useRef<HTMLDivElement>(null);
  const pinnedRef = useRef(true);
  const [isPinned, setIsPinned] = useState(true);

  const updatePinnedFromScroll = useCallback(() => {
    const el = containerRef.current;
    if (!el) return;
    const near = isNearBottom({
      scrollHeight: el.scrollHeight,
      scrollTop: el.scrollTop,
      clientHeight: el.clientHeight,
    });
    pinnedRef.current = near;
    setIsPinned(near);
  }, []);

  useEffect(() => {
    const container = containerRef.current;
    const sentinel = bottomSentinelRef.current;
    if (!container || !sentinel) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (!entry) return;
        const next = pinnedFromSentinelIntersection(entry.isIntersecting);
        pinnedRef.current = next;
        setIsPinned(next);
      },
      { root: container, threshold: 0 },
    );
    observer.observe(sentinel);
    return () => observer.disconnect();
  }, []);

  const scrollToBottom = useCallback((opts?: { force?: boolean; behavior?: ScrollBehavior }) => {
    const force = opts?.force ?? false;
    const behavior = opts?.behavior ?? "auto";
    if (!force && !pinnedRef.current) return;

    const el = containerRef.current;
    if (!el) return;

    requestAnimationFrame(() => {
      requestAnimationFrame(() => {
        if (force) {
          pinnedRef.current = true;
          setIsPinned(true);
        } else if (!pinnedRef.current) {
          return;
        }
        el.scrollTo({ top: el.scrollHeight, behavior });
      });
    });
  }, []);

  const onContainerScroll = useCallback(() => {
    updatePinnedFromScroll();
  }, [updatePinnedFromScroll]);

  return {
    containerRef,
    bottomSentinelRef,
    isPinned,
    scrollToBottom,
    onContainerScroll,
  };
}
