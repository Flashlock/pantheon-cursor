import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";

import {
  handleExplorerListKeyDown,
  handleSidebarListKeyDown,
  isEditableTarget,
  isInsideOpenMenu,
  nextPickerIndex,
} from "../composer/hotkeys";

export function useSidebarListNavigation<T>({
  items,
  open = true,
  activeId,
  getItemId,
  onActivate,
  onArrowLeft,
  allowArrowLeft = true,
  isDirectory,
}: {
  items: T[];
  open?: boolean;
  activeId?: string;
  getItemId: (item: T) => string;
  onActivate: (item: T, index: number) => void;
  onArrowLeft?: () => void;
  allowArrowLeft?: boolean;
  isDirectory?: (item: T, index: number) => boolean;
}) {
  const listRef = useRef<HTMLDivElement>(null);
  const rowRefs = useRef<Array<HTMLElement | null>>([]);
  const [focusedIndex, setFocusedIndex] = useState(0);
  const explorerMode = Boolean(isDirectory || onArrowLeft);

  const itemsRef = useRef(items);
  itemsRef.current = items;
  const focusedIndexRef = useRef(0);
  focusedIndexRef.current = focusedIndex;
  const onActivateRef = useRef(onActivate);
  onActivateRef.current = onActivate;

  const initializedRef = useRef(false);
  useLayoutEffect(() => {
    if (initializedRef.current || items.length === 0) return;
    if (activeId !== undefined) {
      const index = items.findIndex((item) => getItemId(item) === activeId);
      setFocusedIndex(index >= 0 ? index : 0);
    }
    initializedRef.current = true;
  }, [activeId, getItemId, items]);

  useEffect(() => {
    setFocusedIndex((current) => (items.length === 0 ? 0 : Math.min(current, items.length - 1)));
  }, [items.length]);

  useEffect(() => {
    rowRefs.current[focusedIndex]?.scrollIntoView({ block: "nearest" });
  }, [focusedIndex]);

  useLayoutEffect(() => {
    if (!open) return;
    listRef.current?.focus({ preventScroll: true });
  }, [open]);

  const handleKeyDownCapture = useCallback(
    (event: ReactKeyboardEvent) => {
      if (isEditableTarget(event.target)) return;
      if (isInsideOpenMenu(event.target)) return;

      const activateAt = (index: number) => {
        const item = items[index];
        if (item) onActivate(item, index);
      };

      const handled = explorerMode
        ? handleExplorerListKeyDown(event, {
            length: items.length,
            focusedIndex,
            setFocusedIndex,
            onActivate: activateAt,
            isDirectory: (index) => {
              const item = items[index];
              return item ? Boolean(isDirectory?.(item, index)) : false;
            },
            onArrowLeft,
            allowArrowLeft,
          })
        : handleSidebarListKeyDown(event, {
            length: items.length,
            focusedIndex,
            setFocusedIndex,
            onActivate: activateAt,
          });

      if (handled) {
        event.preventDefault();
        event.stopPropagation();
        listRef.current?.focus({ preventScroll: true });
      }
    },
    [allowArrowLeft, explorerMode, focusedIndex, isDirectory, items, onActivate, onArrowLeft],
  );

  const focusList = useCallback(() => {
    listRef.current?.focus({ preventScroll: true });
  }, []);

  const move = useCallback((direction: "up" | "down") => {
    setFocusedIndex((current) => nextPickerIndex(current, itemsRef.current.length, direction));
  }, []);

  const activate = useCallback(() => {
    const index = focusedIndexRef.current;
    const item = itemsRef.current[index];
    if (item) onActivateRef.current(item, index);
  }, []);

  const setRowRef = useCallback((index: number, element: HTMLElement | null) => {
    rowRefs.current[index] = element;
  }, []);

  return {
    listRef,
    focusedIndex,
    setFocusedIndex,
    handleKeyDownCapture,
    focusList,
    move,
    activate,
    setRowRef,
  };
}
