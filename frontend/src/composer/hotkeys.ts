import type { ConfigOption } from "../types";
import { normalizePath } from "../mentions";

export type PickerKind = "mention";

export function nextPickerIndex(current: number, length: number, direction: "up" | "down"): number {
  if (length <= 0) return 0;
  if (direction === "down") return current >= length - 1 ? 0 : current + 1;
  return current <= 0 ? length - 1 : current - 1;
}

export function cycleModeOption(modeOption: ConfigOption | undefined): { id: string; value: string } | null {
  const options = modeOption?.options ?? [];
  if (options.length < 2 || !modeOption) return null;
  const current = String(modeOption.currentValue ?? modeOption.value ?? options[0].value);
  const index = options.findIndex((option) => option.value === current);
  const next = options[(index + 1) % options.length];
  return { id: modeOption.id, value: next.value };
}

export function isModelPickerShortcut(event: Pick<KeyboardEvent, "key" | "ctrlKey" | "metaKey">): boolean {
  return event.key === "/" && (event.ctrlKey || event.metaKey);
}

export function isModeCycleShortcut(event: Pick<KeyboardEvent, "key" | "shiftKey" | "ctrlKey" | "metaKey">): boolean {
  return event.key === "Tab" && event.shiftKey && !event.ctrlKey && !event.metaKey;
}

export function isSendShortcut(event: Pick<KeyboardEvent, "key" | "ctrlKey" | "metaKey" | "shiftKey">): boolean {
  return event.key === "Enter" && (event.ctrlKey || event.metaKey) && !event.shiftKey;
}

type ModifierKeyEvent = Pick<KeyboardEvent, "key" | "ctrlKey" | "metaKey" | "shiftKey">;

function hasPrimaryModifier(event: ModifierKeyEvent): boolean {
  return event.ctrlKey || event.metaKey;
}

export function isToggleChatShortcut(event: ModifierKeyEvent): boolean {
  return event.key.toLowerCase() === "l" && hasPrimaryModifier(event) && !event.shiftKey;
}

export function isToggleExplorerShortcut(event: ModifierKeyEvent): boolean {
  return event.key.toLowerCase() === "e" && hasPrimaryModifier(event) && event.shiftKey;
}

export function isToggleChatManagerShortcut(event: ModifierKeyEvent): boolean {
  return event.key.toLowerCase() === "l" && hasPrimaryModifier(event) && event.shiftKey;
}

export function isNewChatShortcut(event: ModifierKeyEvent): boolean {
  return event.key.toLowerCase() === "n" && hasPrimaryModifier(event) && event.shiftKey;
}

export function isFocusFileSearchShortcut(event: ModifierKeyEvent): boolean {
  return event.key.toLowerCase() === "f" && hasPrimaryModifier(event) && event.shiftKey;
}

export function isSaveFileShortcut(event: ModifierKeyEvent): boolean {
  return event.key.toLowerCase() === "s" && hasPrimaryModifier(event) && !event.shiftKey;
}

export function handleSidebarListKeyDown(
  event: Pick<KeyboardEvent, "key">,
  options: {
    length: number;
    focusedIndex: number;
    setFocusedIndex: (index: number) => void;
    onActivate: (index: number) => void;
  },
): boolean {
  if (options.length === 0) return false;
  if (event.key === "ArrowDown") {
    options.setFocusedIndex(nextPickerIndex(options.focusedIndex, options.length, "down"));
    return true;
  }
  if (event.key === "ArrowUp") {
    options.setFocusedIndex(nextPickerIndex(options.focusedIndex, options.length, "up"));
    return true;
  }
  if (event.key === "Enter") {
    options.onActivate(options.focusedIndex);
    return true;
  }
  return false;
}

export function parentDirectory(path: string): string {
  const normalized = normalizePath(path).replace(/\/$/, "");
  if (!normalized) return "";
  const parts = normalized.split("/");
  parts.pop();
  return parts.join("/");
}

export function handleExplorerListKeyDown(
  event: Pick<KeyboardEvent, "key">,
  options: {
    length: number;
    focusedIndex: number;
    setFocusedIndex: (index: number) => void;
    onActivate: (index: number) => void;
    isDirectory: (index: number) => boolean;
    onArrowLeft?: () => void;
    allowArrowLeft?: boolean;
  },
): boolean {
  if (handleSidebarListKeyDown(event, options)) return true;
  if (options.length === 0) return false;
  if (event.key === "ArrowRight" && options.isDirectory(options.focusedIndex)) {
    options.onActivate(options.focusedIndex);
    return true;
  }
  if (event.key === "ArrowLeft" && options.allowArrowLeft !== false && options.onArrowLeft) {
    options.onArrowLeft();
    return true;
  }
  return false;
}

/** True when the event target sits inside an open Joy popup (menu or Select listbox). */
export function isInsideOpenMenu(target: EventTarget | null): boolean {
  if (!target || typeof target !== "object") return false;
  const element = target as Element;
  if (typeof element.closest !== "function") return false;
  return Boolean(element.closest('[role="menu"], [role="listbox"][data-popper-placement]'));
}

export function isEditableTarget(target: EventTarget | null): boolean {
  if (!target || typeof target !== "object") return false;
  const element = target as { tagName?: string; isContentEditable?: boolean };
  if (!element.tagName) return false;
  const tag = element.tagName;
  return Boolean(element.isContentEditable) || tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
}

/** Lexical KEY_DOWN_COMMAND passes a native KeyboardEvent, not React's synthetic event. */
export function keyboardEventFrom(
  event: KeyboardEvent | { nativeEvent?: KeyboardEvent; key: string; shiftKey: boolean; ctrlKey: boolean; metaKey: boolean },
): Pick<KeyboardEvent, "key" | "shiftKey" | "ctrlKey" | "metaKey"> {
  if ("nativeEvent" in event && event.nativeEvent instanceof KeyboardEvent) {
    return event.nativeEvent;
  }
  return event as KeyboardEvent;
}
