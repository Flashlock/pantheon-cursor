import type {
  Chat,
  ChatTranscript,
  CursorSetup,
  FileContent,
  FileEntry,
  HitlItem,
  PantheonBootstrap,
  StreamEvent,
} from "./types";

const bootstrap = (): PantheonBootstrap => {
  const value = window.__PANTHEON__;
  if (!value?.proxyBasePath || !value.mfeSession) throw new Error("Pantheon bootstrap is unavailable");
  return value;
};

const proxyUrl = (path: string) => {
  const p = bootstrap();
  const origin = p.hubBaseUrl || window.location.origin;
  return new URL(`${p.proxyBasePath.replace(/\/$/, "")}${path}`, origin).toString();
};

const detail = async (response: Response) => {
  try {
    const body = (await response.json()) as {
      detail?: unknown;
      message?: unknown;
      code?: unknown;
      status?: unknown;
    };
    if (body.code === "acp_unavailable") {
      const status = body.status != null ? String(body.status) : "unavailable";
      const message = body.detail != null ? String(body.detail) : "Cursor ACP is unavailable";
      return `Cursor ACP ${status}: ${message}`;
    }
    return String(body.detail ?? body.message ?? response.statusText);
  } catch {
    return response.statusText || `Request failed (${response.status})`;
  }
};

export class HttpError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "HttpError";
  }
}

async function request<T>(path: string, init: RequestInit = {}, timeoutMs = 30_000): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(proxyUrl(path), {
      ...init,
      signal: init.signal ?? controller.signal,
      headers: {
        Accept: "application/json",
        "X-Pantheon-Mfe-Session": bootstrap().mfeSession,
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
    });
    if (!response.ok) throw new Error(await detail(response));
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw new Error("Request timed out");
    throw error;
  } finally {
    window.clearTimeout(timeout);
  }
}

const unwrap = <T>(value: T[] | Record<string, T[]> | undefined, key: string): T[] =>
  Array.isArray(value) ? value : ((value as Record<string, T[]> | undefined)?.[key] ?? []);

const normalizeChat = (chat: Chat & { chatId?: string }): Chat => ({ ...chat, id: chat.id || chat.chatId || "" });
const normalizeFile = (entry: string | FileEntry): FileEntry =>
  typeof entry === "string" ? { path: entry, name: entry.split("/").pop(), type: "file" } : entry;

export const api = {
  listChats: async () =>
    unwrap<Chat & { chatId?: string }>(await request<Array<Chat & { chatId?: string }> | { chats: Array<Chat & { chatId?: string }> }>("/api/v1/chats"), "chats").map(normalizeChat),
  createChat: async (title = "New chat") =>
    normalizeChat(await request<Chat & { chatId?: string }>("/api/v1/chats", { method: "POST", body: JSON.stringify({ title }) })),
  renameChat: async (id: string, title: string) =>
    normalizeChat(await request<Chat & { chatId?: string }>(`/api/v1/chats/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ title }),
    })),
  deleteChat: (id: string) => request<void>(`/api/v1/chats/${encodeURIComponent(id)}`, { method: "DELETE" }),
  loadChat: (chatId: string) => request<Record<string, unknown>>(`/api/v1/chats/${encodeURIComponent(chatId)}/load`, { method: "POST" }),
  getTranscript: (chatId: string) =>
    request<ChatTranscript>(`/api/v1/chats/${encodeURIComponent(chatId)}/transcript`),
  setConfig: (chatId: string, optionId: string, value: unknown) =>
    request<Record<string, unknown>>(`/api/v1/chats/${encodeURIComponent(chatId)}/config`, {
      method: "POST",
      body: JSON.stringify({ optionId, value }),
    }),
  setMode: (chatId: string, modeId: string) =>
    request<Record<string, unknown>>(`/api/v1/chats/${encodeURIComponent(chatId)}/mode`, {
      method: "POST",
      body: JSON.stringify({ modeId }),
    }),
  createDraft: () => request<Record<string, unknown>>("/api/v1/drafts", { method: "POST" }),
  setDraftConfig: (sessionId: string, optionId: string, value: unknown) =>
    request<Record<string, unknown>>(`/api/v1/drafts/${encodeURIComponent(sessionId)}/config`, {
      method: "POST",
      body: JSON.stringify({ optionId, value }),
    }),
  setDraftMode: (sessionId: string, modeId: string) =>
    request<Record<string, unknown>>(`/api/v1/drafts/${encodeURIComponent(sessionId)}/mode`, {
      method: "POST",
      body: JSON.stringify({ modeId }),
    }),
  promoteDraft: async (sessionId: string, title = "New chat") =>
    normalizeChat(
      await request<Chat & { chatId?: string }>(`/api/v1/drafts/${encodeURIComponent(sessionId)}/promote`, {
        method: "POST",
        body: JSON.stringify({ title }),
      }),
    ),
  deleteDraft: (sessionId: string) =>
    request<void>(`/api/v1/drafts/${encodeURIComponent(sessionId)}`, { method: "DELETE" }),
  prompt: async (chatId: string, prompt: string) => {
    const response = await fetch(proxyUrl(`/api/v1/chats/${encodeURIComponent(chatId)}/prompt`), {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-Pantheon-Mfe-Session": bootstrap().mfeSession,
      },
      body: JSON.stringify({ text: prompt }),
    });
    if (response.status === 202) return;
    if (!response.ok) throw new HttpError(await detail(response), response.status);
  },
  cancel: (chatId: string) =>
    request<void>(`/api/v1/chats/${encodeURIComponent(chatId)}/cancel`, { method: "POST" }),
  listFiles: async (pattern = "*") =>
    unwrap<string | FileEntry>(
      await request<Array<string | FileEntry> | { files: Array<string | FileEntry> }>(`/api/v1/files?pattern=${encodeURIComponent(pattern || "*")}`),
      "files",
    ).map(normalizeFile),
  listDir: async (path = "") =>
    unwrap<string | FileEntry>(
      await request<{ entries: Array<string | FileEntry> }>(`/api/v1/files?path=${encodeURIComponent(path)}`),
      "entries",
    ).map(normalizeFile),
  searchFiles: async (query: string) =>
    unwrap<FileEntry>(
      await request<FileEntry[] | { matches: FileEntry[] }>(`/api/v1/files/search?query=${encodeURIComponent(query)}`),
      "matches",
    ),
  searchPaths: async (query: string) =>
    unwrap<string | FileEntry>(
      await request<{ paths: Array<string | FileEntry>; entries?: FileEntry[] }>(
        `/api/v1/files/paths?query=${encodeURIComponent(query)}`,
      ),
      "paths",
    ).map(normalizeFile),
  readFile: (path: string) =>
    request<FileContent>(`/api/v1/files/content?path=${encodeURIComponent(path)}`),
  readPlan: (path: string) =>
    request<
      FileContent & {
        absolutePath?: string;
        sessionId?: string;
        name?: string;
        body?: string;
        todos?: Array<{ id?: string; content?: string; status?: string }>;
      }
    >(`/api/v1/plans/content?path=${encodeURIComponent(path)}`),
  writeFile: (path: string, content: string) =>
    request<FileContent>(`/api/v1/files/content?path=${encodeURIComponent(path)}`, { method: "PUT", body: JSON.stringify({ content }) }),
  deleteFile: (path: string) =>
    request<{ path: string; deleted: boolean }>(
      `/api/v1/files/content?path=${encodeURIComponent(path)}`,
      { method: "DELETE" },
    ),
  renameFile: (fromPath: string, toPath: string) =>
    request<{ path: string; renamed: boolean }>("/api/v1/files/rename", {
      method: "POST",
      body: JSON.stringify({ fromPath, toPath }),
    }),
  activeHitl: async () =>
    unwrap<HitlItem>(
      await request<HitlItem[] | { items: HitlItem[] } | { active: HitlItem[] }>("/api/v1/hitl/active"),
      "items",
    ).map((item) => ({ ...item, breakpointId: item.breakpointId || item.id || "" })),
  resolveHitl: (breakpointId: string, resolution: unknown) =>
    request<void>(`/api/v1/hitl/${encodeURIComponent(breakpointId)}/resolve`, {
      method: "POST",
      body: JSON.stringify({ answer: resolution }),
    }),
  getCursorSetup: () => request<CursorSetup>("/api/v1/cursor/setup"),
  installCursorAgent: () => request<CursorSetup>("/api/v1/cursor/install", { method: "POST" }, 120_000),
  startCursorLogin: () =>
    request<CursorSetup & { loginUrl?: string }>("/api/v1/cursor/login/start", { method: "POST" }, 60_000),
  saveCursorApiKey: (apiKey: string) =>
    request<CursorSetup>("/api/v1/cursor/login/api-key", {
      method: "POST",
      body: JSON.stringify({ apiKey }),
    }),
  logoutCursor: () => request<CursorSetup>("/api/v1/cursor/logout", { method: "POST" }),
};

export async function streamEvents(
  chatId: string,
  onEvent: (event: StreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await fetch(
    proxyUrl(`/api/v1/chats/${encodeURIComponent(chatId)}/events`),
    {
      signal,
      headers: {
        Accept: "text/event-stream",
        "X-Pantheon-Mfe-Session": bootstrap().mfeSession,
      },
    },
  );
  if (!response.ok) throw new HttpError(await detail(response), response.status);
  if (!response.body) throw new Error("Event stream is unavailable");

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (!signal.aborted) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    const frames = buffer.split(/\r?\n\r?\n/);
    buffer = frames.pop() ?? "";
    for (const frame of frames) {
      const data = frame
        .split(/\r?\n/)
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trimStart())
        .join("\n");
      if (!data || data === "[DONE]") continue;
      try {
        const event = JSON.parse(data) as StreamEvent;
        onEvent(event);
      } catch {
        onEvent({ type: "unknown", content: data });
      }
    }
  }
}
