import { beforeEach, describe, expect, it, vi } from "vitest";

import { api, streamEvents } from "./client";

beforeEach(() => {
  vi.stubGlobal("window", {
    __PANTHEON__: {
      hubBaseUrl: "http://hub.test",
      proxyBasePath: "/proxy/instances/cursor",
      mfeSession: "mfe-session",
    },
    location: { origin: "http://hub.test" },
    setTimeout,
    clearTimeout,
  });
});

describe("Cursor API client", () => {
  it("uses the ACP config option field expected by the backend", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(null, { status: 204 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await api.setConfig("chat/id", "model", "gpt");

    expect(fetchMock).toHaveBeenCalledWith(
      "http://hub.test/proxy/instances/cursor/api/v1/chats/chat%2Fid/config",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ optionId: "model", value: "gpt" }),
      }),
    );
  });

  it("accepts async prompt responses", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ accepted: true }), { status: 202 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await api.prompt("chat/id", "hello");

    expect(fetchMock).toHaveBeenCalledWith(
      "http://hub.test/proxy/instances/cursor/api/v1/chats/chat%2Fid/prompt",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ text: "hello" }),
      }),
    );
  });

  it("loads retained transcript over REST", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          chatId: "chat/id",
          sessionId: "s1",
          running: false,
          events: [{ type: "message", role: "user", text: "hi" }],
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    const transcript = await api.getTranscript("chat/id");

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://hub.test/proxy/instances/cursor/api/v1/chats/chat%2Fid/transcript",
    );
    expect(transcript.running).toBe(false);
    expect(transcript.events).toHaveLength(1);
  });

  it("streams from the chat-scoped replay endpoint", async () => {
    const body = new ReadableStream({
      start(controller) {
        controller.enqueue(
          new TextEncoder().encode(
            'data: {"type":"message","content":"hello"}\n\n',
          ),
        );
        controller.close();
      },
    });
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(body, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const events: unknown[] = [];

    await streamEvents("chat/id", (event) => events.push(event), new AbortController().signal);

    expect(fetchMock.mock.calls[0][0]).toBe(
      "http://hub.test/proxy/instances/cursor/api/v1/chats/chat%2Fid/events",
    );
    expect(events).toEqual([{ type: "message", content: "hello" }]);
  });
});
