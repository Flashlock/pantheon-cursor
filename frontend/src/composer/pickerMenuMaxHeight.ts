export const PICKER_MENU_MAX_CAP = 240;
export const PICKER_MENU_MIN_CAP = 80;
export const PICKER_MENU_VIEWPORT_GAP = 8;

/** Clamp mention/picker menu height to available viewport space above/below the anchor. */
export function computeClampedMenuMaxHeight(
  available: number,
  maxCap = PICKER_MENU_MAX_CAP,
  minCap = PICKER_MENU_MIN_CAP,
): number {
  if (!Number.isFinite(available)) return maxCap;
  return Math.max(minCap, Math.min(maxCap, Math.floor(available)));
}

export function availableSpaceForPlacement(
  placement: string,
  referenceY: number,
  referenceHeight: number,
  viewportTop: number,
  viewportBottom: number,
  gap = PICKER_MENU_VIEWPORT_GAP,
): number {
  if (placement.startsWith("top")) {
    return referenceY - viewportTop - gap;
  }
  return viewportBottom - (referenceY + referenceHeight) - gap;
}
