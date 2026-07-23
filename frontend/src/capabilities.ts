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

function legacyModeOption(modes: SessionState["modes"]): ConfigOption[] {
  const parsed = modes as {
    currentModeId?: string;
    availableModes?: Array<{ id: string; name?: string; description?: string }>;
  } | undefined;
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

export function capabilitiesFromSession(value: SessionState): Capabilities {
  const rawOptions = asConfigOptions(value.configOptions);
  const modeFromConfig = rawOptions.find(isModeOption);
  const modelOptions = rawOptions.filter(isModelOption);
  const modes = modeFromConfig ? [modeFromConfig] : legacyModeOption(value.modes);
  return {
    models: modelOptions,
    modes,
    configOptions: rawOptions.filter((option) => !isModelOption(option) && !isModeOption(option)),
  };
}
