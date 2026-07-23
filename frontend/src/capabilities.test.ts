import { describe, expect, it } from "vitest";

import { capabilitiesFromSession } from "./capabilities";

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
});
