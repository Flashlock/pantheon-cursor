import { Box, Option, Select, Tooltip } from "@mui/joy";

import type { Capabilities } from "../types";
import { modeAccent, modeButtonSx } from "./modeTheme";

const selectSx = { fontSize: 11, maxWidth: 135, minHeight: 28 } as const;
const listboxSlotProps = { listbox: { placement: "top-start" as const } };

export default function ConfigPickers({
  capabilities,
  disabled,
  change,
  modelListboxOpen,
  onModelListboxOpenChange,
}: {
  capabilities: Capabilities;
  disabled: boolean;
  change: (id: string, value: unknown) => void;
  modelListboxOpen?: boolean;
  onModelListboxOpenChange?: (open: boolean) => void;
}) {
  const modelOption = capabilities.models?.[0];
  const modeOption = capabilities.modes?.[0];
  const accent = modeAccent(capabilities);

  const currentModelId = modelOption
    ? String(modelOption.currentValue ?? modelOption.value ?? "")
    : null;
  const currentModeId = modeOption ? String(modeOption.currentValue ?? modeOption.value ?? "") : null;

  return (
    <Box className="config-menus config-pickers">
      <Tooltip title={modelOption ? "Model (Ctrl+/)" : "Model selection not available from Cursor ACP"}>
        <span>
          <Select
            size="sm"
            variant="plain"
            value={currentModelId}
            placeholder="Model"
            disabled={disabled || !modelOption}
            onChange={(_, value) => {
              if (value !== null && modelOption) change(modelOption.id, value);
            }}
            listboxOpen={modelListboxOpen}
            onListboxOpenChange={(open) => onModelListboxOpenChange?.(open)}
            slotProps={listboxSlotProps}
            sx={selectSx}
          >
            {(modelOption?.options || []).map((choice) => (
              <Option key={choice.value} value={choice.value}>
                {choice.name || choice.label || choice.value}
              </Option>
            ))}
          </Select>
        </span>
      </Tooltip>
      <Tooltip title="Mode (Shift+Tab to cycle)">
        <span>
          <Select
            size="sm"
            variant="soft"
            value={currentModeId}
            placeholder="Mode"
            disabled={disabled || !modeOption}
            onChange={(_, value) => {
              if (value !== null && modeOption) change(modeOption.id, value);
            }}
            slotProps={listboxSlotProps}
            className={`mode-button mode-${accent}`}
            sx={{ ...selectSx, ...modeButtonSx(accent) }}
          >
            {(modeOption?.options || []).map((choice) => (
              <Option key={choice.value} value={choice.value}>
                {choice.name || choice.label || choice.value}
              </Option>
            ))}
          </Select>
        </span>
      </Tooltip>
    </Box>
  );
}
