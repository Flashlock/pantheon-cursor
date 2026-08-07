import type { Capabilities, ConfigOption } from "./types";

type SessionState = {
  configOptions?: unknown;
  modes?: unknown;
};

function asConfigOptions(value: unknown): ConfigOption[] {
  return Array.isArray(value) ? (value as ConfigOption[]) : [];
}

function isModeOption(option: ConfigOption) {
  const category = String((option as ConfigOption & { category?: string }).category ?? "");
  return option.id === "mode" || category === "mode";
}

function isModelOption(option: ConfigOption) {
  const category = String((option as ConfigOption & { category?: string }).category ?? "");
  return option.id === "model" || category === "model" || /model/i.test(`${option.id} ${option.name || ""}`);
}

function legacyModes(modes: SessionState["modes"]): {
  currentModeId?: string;
  availableModes?: Array<{ id: string; name?: string; description?: string }>;
} | undefined {
  return modes as
    | {
        currentModeId?: string;
        availableModes?: Array<{ id: string; name?: string; description?: string }>;
      }
    | undefined;
}

function legacyModeOption(modes: SessionState["modes"]): ConfigOption[] {
  const parsed = legacyModes(modes);
  if (!parsed?.availableModes?.length) return [];
  return [{
    id: "__mode",
    name: "Mode",
    currentValue: parsed.currentModeId,
    options: parsed.availableModes.map((mode) => ({
      value: mode.id,
      name: mode.name,
      description: mode.description,
    })),
  }];
}

/** Prefer modes.currentModeId when ACP leaves a stale configOptions mode value. */
function withCurrentModeId(modes: ConfigOption[], sessionModes: SessionState["modes"]): ConfigOption[] {
  const currentModeId = legacyModes(sessionModes)?.currentModeId;
  if (currentModeId == null || currentModeId === "" || modes.length === 0) return modes;
  return modes.map((option, index) =>
    index === 0 ? { ...option, currentValue: currentModeId } : option,
  );
}

export function isModeConfigId(id: string): boolean {
  return id === "__mode" || id === "mode";
}

export function hasPickerOptions(capabilities: Capabilities): boolean {
  return Boolean(
    (capabilities.modes?.[0]?.options?.length ?? 0) > 0
    || (capabilities.models?.[0]?.options?.length ?? 0) > 0,
  );
}

/** Defense in depth: never blank pickers with an empty snapshot. */
export function coalesceCapabilities(
  previous: Capabilities | undefined,
  next: Capabilities,
): Capabilities {
  if (hasPickerOptions(next) || !previous || !hasPickerOptions(previous)) return next;
  return {
    ...previous,
    modes: next.modes?.length ? next.modes : previous.modes,
    models: next.models?.length ? next.models : previous.models,
  };
}

/** Overlay optimistic mode until the backend snapshot acknowledges it. */
export function capabilitiesWithPendingMode(
  capabilities: Capabilities,
  pendingModeId: string | undefined,
): Capabilities {
  if (!pendingModeId || !capabilities.modes?.[0]) return capabilities;
  return {
    ...capabilities,
    modes: capabilities.modes.map((option, index) =>
      index === 0 ? { ...option, currentValue: pendingModeId } : option,
    ),
  };
}

/** @deprecated Use capabilitiesWithPendingMode — kept for existing imports/tests. */
export const capabilitiesWithUserMode = capabilitiesWithPendingMode;

export function modeIdFromCapabilities(capabilities: Capabilities): string | undefined {
  const value = capabilities.modes?.[0]?.currentValue ?? capabilities.modes?.[0]?.value;
  if (value == null || value === "") return undefined;
  return String(value);
}

export function capabilitiesFromSession(value: SessionState): Capabilities {
  const rawOptions = asConfigOptions(value.configOptions);
  const modeFromConfig = rawOptions.find(isModeOption);
  const modelOptions = rawOptions.filter(isModelOption);
  const modes = withCurrentModeId(
    modeFromConfig ? [modeFromConfig] : legacyModeOption(value.modes),
    value.modes,
  );
  return {
    models: modelOptions,
    modes,
    configOptions: rawOptions.filter((option) => !isModelOption(option) && !isModeOption(option)),
  };
}
