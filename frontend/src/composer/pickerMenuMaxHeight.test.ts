import { describe, expect, it } from "vitest";

import {
  availableSpaceForPlacement,
  computeClampedMenuMaxHeight,
  PICKER_MENU_MAX_CAP,
  PICKER_MENU_MIN_CAP,
} from "./pickerMenuMaxHeight";

describe("computeClampedMenuMaxHeight", () => {
  it("caps tall available space at the max", () => {
    expect(computeClampedMenuMaxHeight(800)).toBe(PICKER_MENU_MAX_CAP);
  });

  it("clamps keyboard-shrunk space to available pixels", () => {
    expect(computeClampedMenuMaxHeight(120)).toBe(120);
  });

  it("never goes below the min cap", () => {
    expect(computeClampedMenuMaxHeight(20)).toBe(PICKER_MENU_MIN_CAP);
    expect(computeClampedMenuMaxHeight(-10)).toBe(PICKER_MENU_MIN_CAP);
  });

  it("falls back to max for non-finite input", () => {
    expect(computeClampedMenuMaxHeight(Number.NaN)).toBe(PICKER_MENU_MAX_CAP);
  });
});

describe("availableSpaceForPlacement", () => {
  it("measures space above for top placements", () => {
    expect(availableSpaceForPlacement("top", 200, 40, 0, 700, 8)).toBe(192);
    expect(availableSpaceForPlacement("top-start", 100, 40, 20, 500, 8)).toBe(72);
  });

  it("measures space below for bottom placements", () => {
    expect(availableSpaceForPlacement("bottom", 200, 40, 0, 700, 8)).toBe(452);
  });
});
