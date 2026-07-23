import { describe, expect, it } from "vitest";

import {
  hitlMessageFromToolCall,
  hitlToolDetail,
  resolveHitlMessage,
  toolCallFromHitlPayload,
} from "./hitlDisplay";

describe("hitlDisplay", () => {
  it("finds nested toolCall on stream payload", () => {
    const toolCall = toolCallFromHitlPayload({
      method: "session/request_permission",
      params: {
        toolCall: { title: "Shell", kind: "execute", rawInput: { command: "ls" } },
      },
    });
    expect(toolCall?.title).toBe("Shell");
  });

  it("builds message and detail from toolCall", () => {
    const toolCall = {
      title: "edit_file",
      kind: "edit",
      rawInput: { path: "src/App.tsx" },
    };
    expect(hitlMessageFromToolCall(toolCall)).toBe("edit_file — src/App.tsx");
    expect(hitlToolDetail(toolCall)).toBe("edit · src/App.tsx");
  });

  it("falls back to toolCall when stream message is empty", () => {
    expect(
      resolveHitlMessage("", {
        params: {
          toolCall: { title: "write", rawInput: { target_file: "README.md" } },
        },
      }),
    ).toBe("write — README.md");
  });
});
