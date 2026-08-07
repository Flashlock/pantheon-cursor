import { describe, expect, it } from "vitest";

import {
  cycleModeOption,
  handleExplorerListKeyDown,
  handleSidebarListKeyDown,
  isEditableTarget,
  isFocusFileSearchShortcut,
  isInsideOpenMenu,
  isNewChatShortcut,
  isSaveFileShortcut,
  parentDirectory,
  isToggleChatManagerShortcut,
  isToggleChatShortcut,
  isToggleExplorerShortcut,
  nextPickerIndex,
} from "./hotkeys";

describe("hotkeys", () => {
  it("wraps picker index", () => {
    expect(nextPickerIndex(0, 3, "down")).toBe(1);
    expect(nextPickerIndex(2, 3, "down")).toBe(0);
    expect(nextPickerIndex(0, 3, "up")).toBe(2);
  });

  it("cycles mode options", () => {
    const result = cycleModeOption({
      id: "__mode",
      currentValue: "agent",
      options: [
        { value: "agent", name: "Agent" },
        { value: "plan", name: "Plan" },
        { value: "ask", name: "Ask" },
      ],
    });
    expect(result).toEqual({ id: "__mode", value: "plan" });
  });

  it("returns null when mode cannot cycle", () => {
    expect(cycleModeOption(undefined)).toBeNull();
    expect(
      cycleModeOption({
        id: "mode",
        options: [{ value: "agent" }],
      }),
    ).toBeNull();
  });

  it("matches panel toggle shortcuts", () => {
    expect(isToggleChatShortcut({ key: "l", ctrlKey: true, metaKey: false, shiftKey: false })).toBe(true);
    expect(isToggleChatShortcut({ key: "L", metaKey: true, ctrlKey: false, shiftKey: false })).toBe(true);
    expect(isToggleChatShortcut({ key: "l", ctrlKey: true, metaKey: false, shiftKey: true })).toBe(false);

    expect(isToggleExplorerShortcut({ key: "e", ctrlKey: true, metaKey: false, shiftKey: true })).toBe(true);
    expect(isToggleExplorerShortcut({ key: "e", ctrlKey: true, metaKey: false, shiftKey: false })).toBe(false);

    expect(isToggleChatManagerShortcut({ key: "l", ctrlKey: true, metaKey: false, shiftKey: true })).toBe(true);
    expect(isToggleChatManagerShortcut({ key: "l", ctrlKey: true, metaKey: false, shiftKey: false })).toBe(false);

    expect(isNewChatShortcut({ key: "n", ctrlKey: true, metaKey: false, shiftKey: true })).toBe(true);
    expect(isNewChatShortcut({ key: "n", ctrlKey: true, metaKey: false, shiftKey: false })).toBe(false);

    expect(isFocusFileSearchShortcut({ key: "f", ctrlKey: true, metaKey: false, shiftKey: true })).toBe(true);
    expect(isFocusFileSearchShortcut({ key: "F", metaKey: true, ctrlKey: false, shiftKey: true })).toBe(true);
    expect(isFocusFileSearchShortcut({ key: "f", ctrlKey: true, metaKey: false, shiftKey: false })).toBe(false);

    expect(isSaveFileShortcut({ key: "s", ctrlKey: true, metaKey: false, shiftKey: false })).toBe(true);
    expect(isSaveFileShortcut({ key: "S", metaKey: true, ctrlKey: false, shiftKey: false })).toBe(true);
    expect(isSaveFileShortcut({ key: "s", ctrlKey: true, metaKey: false, shiftKey: true })).toBe(false);
    expect(isSaveFileShortcut({ key: "s", ctrlKey: false, metaKey: false, shiftKey: false })).toBe(false);
  });

  it("navigates sidebar lists with arrow keys and enter", () => {
    let focusedIndex = 1;
    const setFocusedIndex = (index: number) => {
      focusedIndex = index;
    };
    let activated = -1;
    const onActivate = (index: number) => {
      activated = index;
    };

    expect(
      handleSidebarListKeyDown(
        { key: "ArrowDown" },
        { length: 3, focusedIndex, setFocusedIndex, onActivate },
      ),
    ).toBe(true);
    expect(focusedIndex).toBe(2);

    expect(
      handleSidebarListKeyDown(
        { key: "Enter" },
        { length: 3, focusedIndex, setFocusedIndex, onActivate },
      ),
    ).toBe(true);
    expect(activated).toBe(2);

    expect(handleSidebarListKeyDown({ key: "a" }, { length: 0, focusedIndex, setFocusedIndex, onActivate })).toBe(
      false,
    );
  });

  it("detects editable targets", () => {
    expect(isEditableTarget(null)).toBe(false);
    expect(isEditableTarget({} as EventTarget)).toBe(false);
    expect(isEditableTarget({ tagName: "DIV" } as unknown as EventTarget)).toBe(false);
    expect(isEditableTarget({ tagName: "INPUT" } as unknown as EventTarget)).toBe(true);
    expect(isEditableTarget({ tagName: "TEXTAREA" } as unknown as EventTarget)).toBe(true);
    expect(isEditableTarget({ tagName: "SELECT" } as unknown as EventTarget)).toBe(true);
    expect(isEditableTarget({ tagName: "DIV", isContentEditable: true } as unknown as EventTarget)).toBe(true);
  });

  it("detects Joy Popper mention menus and Select listboxes", () => {
    expect(isInsideOpenMenu(null)).toBe(false);

    const menuItem = {
      closest: (selector: string) =>
        selector.includes('[role="menu"]') || selector.startsWith('[role="menu"]')
          ? ({ role: "menu" } as unknown as Element)
          : null,
    };
    expect(isInsideOpenMenu(menuItem as unknown as EventTarget)).toBe(true);

    const listboxOption = {
      closest: (selector: string) =>
        selector.includes('[role="listbox"][data-popper-placement]')
          ? ({ role: "listbox" } as unknown as Element)
          : null,
    };
    expect(isInsideOpenMenu(listboxOption as unknown as EventTarget)).toBe(true);

    const plain = { closest: () => null };
    expect(isInsideOpenMenu(plain as unknown as EventTarget)).toBe(false);
  });

  it("resolves parent directory paths", () => {
    expect(parentDirectory("agents/cursor")).toBe("agents");
    expect(parentDirectory("README.md")).toBe("");
  });

  it("handles explorer left and right arrows", () => {
    let focusedIndex = 0;
    const setFocusedIndex = (index: number) => {
      focusedIndex = index;
    };
    let activated = -1;
    let wentUp = false;
    const onActivate = (index: number) => {
      activated = index;
    };

    expect(
      handleExplorerListKeyDown(
        { key: "ArrowRight" },
        {
          length: 2,
          focusedIndex: 0,
          setFocusedIndex,
          onActivate,
          isDirectory: (index) => index === 0,
          onArrowLeft: () => {
            wentUp = true;
          },
        },
      ),
    ).toBe(true);
    expect(activated).toBe(0);

    activated = -1;
    expect(
      handleExplorerListKeyDown(
        { key: "ArrowRight" },
        {
          length: 2,
          focusedIndex: 1,
          setFocusedIndex,
          onActivate,
          isDirectory: (index) => index === 0,
          onArrowLeft: () => {
            wentUp = true;
          },
        },
      ),
    ).toBe(false);

    expect(
      handleExplorerListKeyDown(
        { key: "ArrowLeft" },
        {
          length: 2,
          focusedIndex,
          setFocusedIndex,
          onActivate,
          isDirectory: () => false,
          onArrowLeft: () => {
            wentUp = true;
          },
        },
      ),
    ).toBe(true);
    expect(wentUp).toBe(true);
  });
});
