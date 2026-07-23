import type { Capabilities } from "../types";

export type ModeAccent = "agent" | "plan" | "ask";

export function currentModeId(capabilities: Capabilities): string {
  const mode = capabilities.modes?.[0];
  return String(mode?.currentValue ?? mode?.value ?? "agent");
}

export function modeAccentFromId(modeId: string): ModeAccent {
  const normalized = modeId.toLowerCase();
  if (normalized.includes("plan")) return "plan";
  if (normalized.includes("ask")) return "ask";
  return "agent";
}

export function modeAccent(capabilities: Capabilities): ModeAccent {
  return modeAccentFromId(currentModeId(capabilities));
}

/** MUI Joy sx snippets aligned with Cursor composer accents. */
export function modeButtonSx(accent: ModeAccent) {
  if (accent === "plan") {
    return {
      color: "#e7b24a",
      borderColor: "rgba(231, 178, 74, 0.45)",
      backgroundColor: "rgba(231, 178, 74, 0.12)",
      "&:hover": { backgroundColor: "rgba(231, 178, 74, 0.2)" },
    };
  }
  if (accent === "ask") {
    return {
      color: "#6fcf97",
      borderColor: "rgba(111, 207, 151, 0.45)",
      backgroundColor: "rgba(111, 207, 151, 0.12)",
      "&:hover": { backgroundColor: "rgba(111, 207, 151, 0.2)" },
    };
  }
  return {
    color: "#b4b8c2",
    borderColor: "rgba(180, 184, 194, 0.35)",
    backgroundColor: "rgba(180, 184, 194, 0.08)",
    "&:hover": { backgroundColor: "rgba(180, 184, 194, 0.14)" },
  };
}

export function modeSendSx(accent: ModeAccent) {
  if (accent === "plan") {
    return {
      backgroundColor: "#c9982e",
      color: "#1a1408",
      "&:hover": { backgroundColor: "#e7b24a" },
      "&:disabled": { backgroundColor: "rgba(201, 152, 46, 0.35)", color: "#6a5a30" },
    };
  }
  if (accent === "ask") {
    return {
      backgroundColor: "#4fa872",
      color: "#081a10",
      "&:hover": { backgroundColor: "#6fcf97" },
      "&:disabled": { backgroundColor: "rgba(79, 168, 114, 0.35)", color: "#2a4a36" },
    };
  }
  return {
    backgroundColor: "#4a4e58",
    color: "#f0f1f4",
    "&:hover": { backgroundColor: "#5c616d" },
    "&:disabled": { backgroundColor: "rgba(74, 78, 88, 0.45)", color: "#888b94" },
  };
}
