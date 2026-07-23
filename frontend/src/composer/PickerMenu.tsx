import { Popper } from "@mui/base/Popper";
import type { Options } from "@popperjs/core";
import { ListItemDecorator, MenuItem, MenuList } from "@mui/joy";
import { useMemo, type ReactNode } from "react";

import {
  availableSpaceForPlacement,
  computeClampedMenuMaxHeight,
  PICKER_MENU_VIEWPORT_GAP,
} from "./pickerMenuMaxHeight";

export type PickerMenuItem = {
  id: string;
  label: string;
  decorator?: ReactNode;
};

function viewportBounds(): { top: number; bottom: number } {
  const vv = window.visualViewport;
  if (vv) {
    return { top: vv.offsetTop, bottom: vv.offsetTop + vv.height };
  }
  return { top: 0, bottom: window.innerHeight };
}

const pickerModifiers: NonNullable<Options["modifiers"]> = [
  {
    name: "offset",
    options: {
      offset: [0, 5],
    },
  },
  {
    name: "flip",
    enabled: true,
    options: {
      rootBoundary: "viewport",
      padding: PICKER_MENU_VIEWPORT_GAP,
    },
  },
  {
    name: "preventOverflow",
    enabled: true,
    options: {
      rootBoundary: "viewport",
      padding: PICKER_MENU_VIEWPORT_GAP,
    },
  },
  {
    name: "maxHeight",
    enabled: true,
    phase: "beforeWrite",
    requires: ["computeStyles"],
    fn({ state }) {
      const { top: viewportTop, bottom: viewportBottom } = viewportBounds();
      const available = availableSpaceForPlacement(
        state.placement,
        state.rects.reference.y,
        state.rects.reference.height,
        viewportTop,
        viewportBottom,
        PICKER_MENU_VIEWPORT_GAP,
      );
      const maxHeight = computeClampedMenuMaxHeight(available);
      state.styles.popper = {
        ...state.styles.popper,
        maxHeight: `${maxHeight}px`,
        width: `${state.rects.reference.width}px`,
        overflow: "hidden",
      };
    },
  },
];

export default function PickerMenu({
  open,
  anchorEl,
  items,
  activeIndex,
  onSelect,
  onHighlight,
  className,
}: {
  open: boolean;
  anchorEl: HTMLElement | null;
  items: PickerMenuItem[];
  activeIndex: number;
  onSelect: (item: PickerMenuItem) => void;
  onHighlight?: (index: number) => void;
  className?: string;
}) {
  const modifiers = useMemo(() => pickerModifiers, []);

  if (items.length === 0) return null;

  return (
    <Popper
      open={open && Boolean(anchorEl)}
      anchorEl={anchorEl}
      placement="top"
      modifiers={modifiers}
      style={{ zIndex: 6 }}
    >
      <MenuList
        className={className ?? "picker-menu mention-menu"}
        size="sm"
        variant="outlined"
        color="neutral"
        sx={{
          maxHeight: "inherit",
          width: "100%",
          overflowY: "auto",
          border: "1px solid #383b45",
          borderRadius: "9px",
          boxShadow: "0 12px 28px #0008",
          backgroundColor: "rgba(20, 22, 27, 0.98)",
          p: "5px",
          gap: 0,
          "--ListItem-radius": "6px",
        }}
        onMouseDown={(event) => {
          // Keep focus in the Lexical composer while selecting mentions.
          event.preventDefault();
        }}
      >
        {items.map((item, index) => (
          <MenuItem
            key={item.id}
            className={index === activeIndex ? "mention-menu-item active" : "mention-menu-item"}
            selected={index === activeIndex}
            onMouseEnter={() => onHighlight?.(index)}
            onClick={() => onSelect(item)}
            sx={{
              justifyContent: "flex-start",
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
              minHeight: 32,
              ...(index === activeIndex
                ? { backgroundColor: "#22242c", color: "#fff" }
                : null),
            }}
          >
            {item.decorator ? <ListItemDecorator>{item.decorator}</ListItemDecorator> : null}
            {item.label}
          </MenuItem>
        ))}
      </MenuList>
    </Popper>
  );
}
