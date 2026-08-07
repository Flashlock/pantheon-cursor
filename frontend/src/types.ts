export interface PantheonBootstrap {
  instanceId: string;
  hubBaseUrl?: string;
  proxyBasePath: string;
  mfeSession: string;
  hitl?: { focusedBreakpointId?: string; queueLength?: number };
}

export interface Chat {
  id: string;
  sessionId?: string;
  title: string;
  updatedAt?: string;
  workspace?: string;
}

export interface ConfigOption {
  id: string;
  name?: string;
  description?: string;
  type?: string;
  currentValue?: unknown;
  value?: unknown;
  options?: Array<{ value: string; name?: string; label?: string; description?: string }>;
}

export interface Capabilities {
  models?: ConfigOption[];
  modes?: ConfigOption[];
  configOptions?: ConfigOption[];
}

export interface FileEntry {
  path: string;
  name?: string;
  type?: "file" | "directory";
  isDirectory?: boolean;
  size?: number;
}

export interface FileContent {
  path: string;
  absolutePath?: string;
  content: string;
  modifiedAt?: string;
}

export type StreamKind =
  | "message"
  | "thought"
  | "tool_call"
  | "tool_result"
  | "file_change"
  | "plan"
  | "plan_card"
  | "plan_link"
  | "todos"
  | "config"
  | "hitl"
  | "stop"
  | "error"
  | "unknown";

/** REST transcript snapshot. `running` is a startup hint only. */
export interface ChatTranscript {
  chatId: string;
  sessionId: string;
  running: boolean;
  events: StreamEvent[];
}

export interface StreamEvent {
  id?: string;
  sessionId?: string;
  type: StreamKind | string;
  role?: "user" | "assistant";
  text?: string;
  content?: unknown;
  title?: string;
  status?: string;
  name?: string;
  input?: unknown;
  output?: unknown;
  plan?: unknown;
  planUri?: string;
  overview?: string;
  todos?: unknown[];
  configOptions?: ConfigOption[];
  modes?: {
    currentModeId?: string;
    availableModes?: Array<Record<string, unknown>>;
  };
  modeId?: string;
  breakpointId?: string;
  chatId?: string;
  method?: string;
  payload?: Record<string, unknown>;
  params?: Record<string, unknown>;
  options?: HitlItem["options"];
  questions?: HitlItem["questions"];
  message?: string;
  reason?: string;
  timestamp?: string;
  path?: string;
  preview?: string;
  toolCallId?: string;
  raw?: unknown;
  /** Silent backend recover turn — never render in chat. */
  pantheonInternal?: boolean;
}

export interface HitlItem {
  breakpointId: string;
  id?: string;
  kind?: "permission" | "question" | "plan" | string;
  type?: string;
  title?: string;
  message?: string;
  description?: string;
  options?: Array<Record<string, unknown>>;
  questions?: Array<Record<string, unknown>>;
  plan?: unknown;
  payload?: Record<string, unknown>;
  sessionId?: string;
  chatId?: string;
}

export interface CursorSetup {
  runtime: "ready" | "missing" | string;
  auth: "ready" | "needed" | "unknown" | string;
  detail?: string;
  seed?: "ready" | "missing" | string;
  loginUrl?: string;
  workspaceAgentDir?: string;
}

declare global {
  interface Window {
    __PANTHEON__?: PantheonBootstrap;
  }
}
