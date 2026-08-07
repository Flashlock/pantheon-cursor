import { describe, expect, it } from "vitest";

import {
  capabilitiesFromSession,
  capabilitiesWithPendingMode,
  coalesceCapabilities,
  hasPickerOptions,
  modeIdFromCapabilities,
} from "./capabilities";

describe("capabilitiesFromSession", () => {
  it("parses legacy modes-only session state", () => {
    const caps = capabilitiesFromSession({
      modes: {
        currentModeId: "agent",
        availableModes: [
          { id: "agent", name: "Agent" },
          { id: "plan", name: "Plan" },
        ],
      },
    });
    expect(caps.modes?.[0]?.id).toBe("__mode");
    expect(caps.modes?.[0]?.options?.map((option) => option.value)).toEqual(["agent", "plan"]);
  });

  it("prefers configOptions mode and model categories", () => {
    const caps = capabilitiesFromSession({
      configOptions: [
        {
          id: "mode",
          category: "mode",
          currentValue: "ask",
          options: [{ value: "ask", name: "Ask" }, { value: "code", name: "Code" }],
        },
        {
          id: "model",
          category: "model",
          currentValue: "auto",
          options: [{ value: "auto", name: "Auto" }],
        },
      ],
    });
    expect(caps.modes?.[0]?.id).toBe("mode");
    expect(caps.models?.[0]?.id).toBe("model");
  });

  it("overlays modes.currentModeId over a stale configOptions mode value", () => {
    const caps = capabilitiesFromSession({
      modes: {
        currentModeId: "ask",
        availableModes: [
          { id: "agent", name: "Agent" },
          { id: "plan", name: "Plan" },
          { id: "ask", name: "Ask" },
        ],
      },
      configOptions: [
        {
          id: "mode",
          category: "mode",
          currentValue: "plan",
          options: [
            { value: "agent", name: "Agent" },
            { value: "plan", name: "Plan" },
            { value: "ask", name: "Ask" },
          ],
        },
      ],
    });
    expect(caps.modes?.[0]?.currentValue).toBe("ask");
  });

  it("preserves pending mode until snapshot ack", () => {
    const caps = capabilitiesFromSession({
      configOptions: [
        {
          id: "mode",
          category: "mode",
          currentValue: "plan",
          options: [{ value: "plan", name: "Plan" }, { value: "ask", name: "Ask" }],
        },
      ],
    });
    const pending = capabilitiesWithPendingMode(caps, "ask");
    expect(modeIdFromCapabilities(pending)).toBe("ask");
    expect(modeIdFromCapabilities(caps)).toBe("plan");
  });

  it("does not blank pickers with an empty snapshot", () => {
    const previous = capabilitiesFromSession({
      configOptions: [
        {
          id: "mode",
          category: "mode",
          currentValue: "agent",
          options: [{ value: "agent", name: "Agent" }, { value: "plan", name: "Plan" }],
        },
        {
          id: "model",
          category: "model",
          currentValue: "auto",
          options: [{ value: "auto", name: "Auto" }],
        },
      ],
    });
    expect(hasPickerOptions(previous)).toBe(true);
    const empty = capabilitiesFromSession({ configOptions: [] });
    const kept = coalesceCapabilities(previous, empty);
    expect(modeIdFromCapabilities(kept)).toBe("agent");
    expect(kept.models?.[0]?.options?.length).toBe(1);
  });
});
