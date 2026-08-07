import {
  Box,
  Button,
  Chip,
  CircularProgress,
  Divider,
  Dropdown,
  IconButton,
  Input,
  Menu,
  MenuButton,
  MenuItem,
  Option,
  Select,
  Sheet,
  Textarea,
  Tooltip,
  Typography,
} from "@mui/joy";
import { AnimatePresence, motion } from "framer-motion";
import {
  Check,
  ChevronRight,
  CircleStop,
  Code2,
  Copy,
  Eye,
  File,
  Files,
  Folder,
  Menu as MenuIcon,
  MessageSquare,
  MoreHorizontal,
  PanelLeftClose,
  PanelRightClose,
  Pencil,
  Plus,
  Save,
  Search,
  Send,
  Trash2,
  X,
} from "lucide-react";
import { forwardRef, useCallback, useEffect, useImperativeHandle, useLayoutEffect, useMemo, useRef, useState, type Ref, type RefObject } from "react";
import { api, HttpError, streamEvents } from "./client";
import {
  capabilitiesFromSession,
  capabilitiesWithPendingMode,
  coalesceCapabilities,
  hasPickerOptions,
  isModeConfigId,
  modeIdFromCapabilities,
} from "./capabilities";
import ComposerEditor, { type ComposerEditorHandle } from "./composer/ComposerEditor";
import { composerKeyFor, useComposerDraftStore } from "./composer/composerDraftStore";
import ConfigPickers from "./composer/configPickers";
import { modeAccent, modeSendSx } from "./composer/modeTheme";
import {
  cycleModeOption,
  isEditableTarget,
  isFocusFileSearchShortcut,
  isInsideOpenMenu,
  isModeCycleShortcut,
  isModelPickerShortcut,
  isSendShortcut,
  isNewChatShortcut,
  isSaveFileShortcut,
  isToggleChatManagerShortcut,
  isToggleChatShortcut,
  isToggleExplorerShortcut,
  keyboardEventFrom,
  nextPickerIndex,
  parentDirectory,
} from "./composer/hotkeys";
import PickerMenu from "./composer/PickerMenu";
import CursorMark from "./CursorMark";
import CursorSetupView from "./CursorSetupView";
import { isCursorSetupReady } from "./cursorSetupGate";
import Markdown from "./Markdown";
import { normalizePath, smartLabels } from "./mentions";
import { isDefaultChatTitle, titleFromPrompt } from "./chat/chatTitle";
import { applyStreamReplay } from "./chat/applyStreamReplay";
import { eventsForChatTransition } from "./chat/eventsTransition";
import { chatIdForHitl, chatIdsWithHitl, hitlForChat } from "./chat/hitlScope";
import PlanEditorView from "./chat/PlanEditorView";
import {
  isCursorPlanPath,
  isOutsideWorkspacePlanPath,
  parsePlanMarkdown,
} from "./chat/planParse";
import {
  normalizePlanTodos,
  planEventKey,
  upsertPlanRecord,
  type PlanRecord,
  type PlanTodo,
} from "./chat/planStatus";
import {
  hitlToolDetail,
  resolveHitlMessage,
  toolCallFromHitlPayload,
} from "./chat/hitlDisplay";
import { nextActiveChatId, shouldAutoStartDraft } from "./chat/nextActiveChatId";
import { isTerminalStreamEvent } from "./chat/turnStream";
import TranscriptView from "./chat/TranscriptView";
import { groupTranscript, shouldSkipDuplicateUserMessage } from "./chat/groupTranscript";
import { eventsScrollFingerprint, shouldAutoScrollOnEvents } from "./chat/scrollEvents";
import { usePinnedScroll } from "./chat/usePinnedScroll";
import { useSidebarListNavigation } from "./chat/useSidebarListNavigation";
import ConfirmDialog from "./components/ConfirmDialog";
import NameDialog from "./components/NameDialog";
import type {
  Capabilities,
  Chat,
  CursorSetup,
  FileContent,
  FileEntry,
  HitlItem,
  StreamEvent,
} from "./types";

type Toast = { id: number; message: string };
type ExplorerDialog =
  | { kind: "create" }
  | { kind: "rename"; entry: FileEntry }
  | { kind: "delete"; entry: FileEntry };

function isValidFileName(name: string): boolean {
  const trimmed = name.trim();
  return !(
    !trimmed
    || trimmed === "."
    || trimmed === ".."
    || trimmed.includes("/")
    || trimmed.includes("\\")
    || /^[a-zA-Z]:/.test(trimmed)
  );
}

type Tab = FileContent & {
  key: string;
  view: "source" | "preview" | "plan";
  draft: string;
  dirty: boolean;
  loading: boolean;
  planBody?: string;
  planTodos?: PlanTodo[];
  planSessionId?: string;
};
type SidebarLayout = "docked" | "drawer";

const MotionSheet = motion.create(Sheet);
const errorText = (error: unknown) => (error instanceof Error ? error.message : String(error));
const NARROW_QUERY = "(max-width: 900px)";
const DRAWER_Z = 6;
const SCRIM_Z = 5;

function useNarrowViewport(): boolean {
  const [narrow, setNarrow] = useState(() =>
    typeof window !== "undefined" ? window.matchMedia(NARROW_QUERY).matches : false,
  );
  useEffect(() => {
    const mq = window.matchMedia(NARROW_QUERY);
    const onChange = () => setNarrow(mq.matches);
    onChange();
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);
  return narrow;
}

function SidebarScrim({ onClose }: { onClose: () => void }) {
  return (
    <Box
      role="presentation"
      onClick={onClose}
      sx={{
        position: "fixed",
        inset: 0,
        zIndex: SCRIM_Z,
        bgcolor: "rgba(0, 0, 0, 0.5)",
      }}
    />
  );
}

function sidebarSheetSx(layout: SidebarLayout, side: "left" | "right") {
  const docked =
    side === "left"
      ? {
          flexShrink: 0,
          width: 224,
          borderRight: "1px solid #24262d",
          "@media (max-width: 1000px)": { width: 190 },
        }
      : {
          flexShrink: 0,
          width: 244,
          borderLeft: "1px solid #24262d",
        };
  // Sit below the topbar so menu/explorer toggles stay visible and tappable.
  const drawer =
    side === "left"
      ? {
          position: "fixed" as const,
          top: 39,
          left: 0,
          bottom: 0,
          width: "min(320px, 86vw)",
          zIndex: DRAWER_Z,
          borderRight: "1px solid #24262d",
          boxShadow: "8px 0 32px rgba(0, 0, 0, 0.45)",
        }
      : {
          position: "fixed" as const,
          top: 39,
          right: 0,
          bottom: 0,
          width: "min(320px, 86vw)",
          zIndex: DRAWER_Z,
          borderLeft: "1px solid #24262d",
          boxShadow: "-8px 0 32px rgba(0, 0, 0, 0.45)",
        };
  return {
    height: "100%",
    minHeight: 0,
    overflow: "hidden",
    display: "flex",
    flexDirection: "column" as const,
    minWidth: 0,
    bgcolor: "#0f1115",
    ...(layout === "drawer" ? drawer : docked),
  };
}

function appendStreamEvent(events: StreamEvent[], event: StreamEvent): StreamEvent[] {
  if (event.pantheonInternal) {
    return events;
  }
  const last = events.at(-1);
  if (
    event.type === "message" &&
    last?.type === "message" &&
    last.role === event.role &&
    event.role === "assistant"
  ) {
    return [...events.slice(0, -1), { ...last, text: `${last.text || ""}${event.text || ""}` }];
  }
  return [...events, event];
}

function sortChatsByUpdatedAt(chats: Chat[]): Chat[] {
  return [...chats].sort(
    (left, right) =>
      (right.updatedAt ?? "").localeCompare(left.updatedAt ?? "") || left.id.localeCompare(right.id),
  );
}

function hitlFromStream(event: StreamEvent): HitlItem | undefined {
  const payload = (event.payload || event.params || {}) as Record<string, unknown>;
  const breakpointId = String(event.breakpointId || event.id || "");
  if (!breakpointId) return undefined;
  const method = String(payload.method || event.method || "");
  const plan = event.plan !== undefined ? event.plan : payload.plan;
  const sessionId = String(event.sessionId || payload.sessionId || "");
  const chatId = String(event.chatId || payload.chatId || "");
  return {
    breakpointId,
    id: breakpointId,
    kind: {
      "session/request_permission": "permission",
      "cursor/ask_question": "question",
      "cursor/create_plan": "plan",
    }[method] || method || "HITL",
    title: String(event.title || payload.title || "Cursor needs your input"),
    message: resolveHitlMessage(event.message, payload),
    options: (event.options || payload.options) as HitlItem["options"],
    questions: (event.questions || payload.questions) as HitlItem["questions"],
    ...(plan != null ? { plan } : {}),
    payload,
    ...(sessionId ? { sessionId } : {}),
    ...(chatId ? { chatId } : {}),
  };
}

const dotRank = (path: string): number =>
  normalizePath(path).split("/").some((segment) => segment.startsWith(".")) ? 1 : 0;

// Deprioritize (never hide) dot files/dirs: they sort after ordinary entries
// but remain selectable when explicitly typed.
const byDotThenPath = (a: FileEntry, b: FileEntry): number =>
  dotRank(a.path) - dotRank(b.path) || a.path.localeCompare(b.path);

// Directories aren't returned by the flat file list, so synthesize them from
// each file's ancestor path segments to make them @-mentionable.
function withDirectoryCandidates(files: FileEntry[]): FileEntry[] {
  const dirs = new Map<string, FileEntry>();
  for (const file of files) {
    const parts = normalizePath(file.path).split("/");
    parts.pop();
    let prefix = "";
    for (const part of parts) {
      if (!part) continue;
      prefix = prefix ? `${prefix}/${part}` : part;
      if (!dirs.has(prefix)) {
        dirs.set(prefix, { path: prefix, name: part, type: "directory", isDirectory: true });
      }
    }
  }
  return [...files, ...dirs.values()];
}

function Toasts({ items, dismiss }: { items: Toast[]; dismiss: (id: number) => void }) {
  return (
    <Box className="toast-stack">
      <AnimatePresence>
        {items.map((toast) => (
          <MotionSheet
            key={toast.id}
            color="danger"
            variant="soft"
            initial={{ opacity: 0, x: 24 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: 24 }}
            onClick={() => void navigator.clipboard.writeText(toast.message)}
            className="error-toast"
          >
            <Box>
              <Typography level="title-sm">Something went wrong</Typography>
              <Typography level="body-xs">{toast.message}</Typography>
              <Typography level="body-xs" sx={{ opacity: 0.65 }}>Click to copy</Typography>
            </Box>
            <IconButton
              size="sm"
              variant="plain"
              onClick={(event) => {
                event.stopPropagation();
                dismiss(toast.id);
              }}
            >
              <X size={15} />
            </IconButton>
          </MotionSheet>
        ))}
      </AnimatePresence>
    </Box>
  );
}

export type ChatSidebarHandle = {
  move: (dir: "up" | "down") => void;
  activate: () => void;
  focusList: () => void;
};

const ChatSidebar = forwardRef(function ChatSidebar(
  {
    chats,
    active,
    loading,
    open,
    layout,
    hitlChatIds,
    select,
    create,
    rename,
    remove,
  }: {
    chats: Chat[];
    active?: string;
    loading: boolean;
    open: boolean;
    layout: SidebarLayout;
    hitlChatIds: Set<string>;
    select: (id: string) => void;
    create: () => void;
    rename: (chat: Chat) => void;
    remove: (chat: Chat) => void;
  },
  ref: Ref<ChatSidebarHandle>,
) {
  const { listRef, focusedIndex, setFocusedIndex, focusList, move, activate, setRowRef } =
    useSidebarListNavigation({
      items: chats,
      open,
      activeId: active,
      getItemId: (chat) => chat.id,
      onActivate: (chat) => select(chat.id),
    });

  useImperativeHandle(ref, () => ({ move, activate, focusList }), [move, activate, focusList]);

  return (
    <Sheet sx={sidebarSheetSx(layout, "left")}>
      <Box className="sidebar-title">
        <Box className="brand"><CursorMark size={16} /><Typography level="title-md">Cursor</Typography></Box>
        <Tooltip title="New chat (Ctrl+Shift+N)"><IconButton size="sm" onClick={create}><Plus size={17} /></IconButton></Tooltip>
      </Box>
      <Divider />
      <Box className="sidebar-section-label"><Typography level="body-xs">CHATS</Typography></Box>
      <Box
        className="sidebar-list"
        sx={{ flex: 1, minHeight: 0, overflow: "auto", px: "7px", py: "4px" }}
        ref={listRef}
        tabIndex={0}
        role="listbox"
        aria-label="Chats"
        aria-activedescendant={chats[focusedIndex] ? `chat-option-${chats[focusedIndex].id}` : undefined}
        onMouseDown={(event) => {
          if (event.target === event.currentTarget) focusList();
        }}
      >
        {loading && <CircularProgress size="sm" sx={{ m: 2 }} />}
        {!loading && chats.length === 0 && <Typography level="body-sm" className="empty-copy">No chats yet</Typography>}
        {chats.map((chat, index) => (
          <Box
            key={chat.id}
            id={`chat-option-${chat.id}`}
            role="option"
            aria-selected={active === chat.id}
            tabIndex={-1}
            className={`chat-row ${active === chat.id ? "active" : ""} ${focusedIndex === index ? "keyboard-focus" : ""} ${hitlChatIds.has(chat.id) ? "has-hitl" : ""}`}
            ref={(element: HTMLDivElement | null) => setRowRef(index, element)}
            onClick={() => {
              setFocusedIndex(index);
              select(chat.id);
            }}
          >
            <MessageSquare size={15} className={hitlChatIds.has(chat.id) ? "chat-hitl-icon" : undefined} />
            <Typography level="body-sm" noWrap>{chat.title || "Untitled"}</Typography>
            {hitlChatIds.has(chat.id) && (
              <Chip size="sm" color="warning" variant="soft" className="chat-hitl-pill">Needs input</Chip>
            )}
            <Dropdown>
              <MenuButton
                slots={{ root: IconButton }}
                slotProps={{
                  root: {
                    size: "sm",
                    variant: "plain",
                    tabIndex: -1,
                    onClick: (event) => event.stopPropagation(),
                  },
                }}
              >
                <MoreHorizontal size={15} />
              </MenuButton>
              <Menu placement="bottom-end" size="sm">
                <MenuItem onClick={() => rename(chat)}><Pencil size={14} />Rename</MenuItem>
                <MenuItem color="danger" onClick={() => remove(chat)}><Trash2 size={14} />Delete</MenuItem>
              </Menu>
            </Dropdown>
          </Box>
        ))}
      </Box>
    </Sheet>
  );
});

function FileSidebar({
  entries,
  loading,
  directory,
  search,
  query,
  open,
  layout,
  searchRef,
  openFile,
  browse,
  createFile,
  renameFile,
  deleteFile,
}: {
  entries: FileEntry[];
  loading: boolean;
  directory: string;
  search: (query: string) => void;
  query: string;
  open: boolean;
  layout: SidebarLayout;
  searchRef: RefObject<HTMLInputElement>;
  openFile: (path: string) => void;
  browse: (path: string) => void;
  createFile: () => void;
  renameFile: (entry: FileEntry) => void;
  deleteFile: (entry: FileEntry) => void;
}) {
  const { listRef, focusedIndex, setFocusedIndex, handleKeyDownCapture, focusList, setRowRef } =
    useSidebarListNavigation({
      items: entries,
      open,
      getItemId: (entry) => entry.path,
      onActivate: (entry) => {
        const directoryEntry = entry.type === "directory" || entry.isDirectory;
        if (directoryEntry) browse(entry.path);
        else openFile(entry.path);
      },
      isDirectory: (entry) => entry.type === "directory" || Boolean(entry.isDirectory),
      allowArrowLeft: !query,
      onArrowLeft: () => {
        if (!directory) return;
        browse(parentDirectory(directory));
      },
    });

  return (
    <Sheet
      onKeyDownCapture={handleKeyDownCapture}
      sx={sidebarSheetSx(layout, "right")}
    >
      <Box className="sidebar-title">
        <Box className="brand"><Files size={16} /><Typography level="title-md">Explorer</Typography></Box>
        <Tooltip title="New file">
          <span>
            <IconButton size="sm" onClick={createFile} disabled={Boolean(query)}>
              <Plus size={17} />
            </IconButton>
          </span>
        </Tooltip>
      </Box>
      <Box sx={{ px: 1, pb: 1 }}>
        <Input
          size="sm"
          value={query}
          onChange={(event) => search(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Escape") {
              event.preventDefault();
              searchRef.current?.blur();
              listRef.current?.focus({ preventScroll: true });
            }
          }}
          placeholder="Search files (Ctrl+Shift+F)"
          startDecorator={<Search size={14} />}
          slotProps={{ input: { ref: searchRef } }}
        />
      </Box>
      <Divider />
      {!query && (
        <Box className="path-crumb">
          <Button size="sm" variant="plain" onClick={() => browse("")}>workspace</Button>
          {directory && <Typography level="body-xs">/ {directory}</Typography>}
        </Box>
      )}
      <Box
        className="sidebar-list"
        sx={{ flex: 1, minHeight: 0, overflow: "auto", px: "7px", pt: "5px", pb: "4px" }}
        ref={listRef}
        tabIndex={0}
        role="listbox"
        aria-label="Files"
        aria-activedescendant={entries[focusedIndex] ? `file-option-${entries[focusedIndex].path}` : undefined}
        onMouseDown={(event) => {
          if (event.target === event.currentTarget) focusList();
        }}
      >
        {loading && <CircularProgress size="sm" sx={{ m: 2 }} />}
        {!loading && entries.length === 0 && <Typography level="body-sm" className="empty-copy">No files found</Typography>}
        {entries.map((entry, index) => {
          const directoryEntry = entry.type === "directory" || entry.isDirectory;
          return (
            <Box
              key={entry.path}
              id={`file-option-${entry.path}`}
              role="option"
              aria-selected={focusedIndex === index}
              tabIndex={-1}
              className={`file-row ${focusedIndex === index ? "keyboard-focus" : ""}`}
              ref={(element: HTMLDivElement | null) => setRowRef(index, element)}
              onClick={() => {
                setFocusedIndex(index);
                if (directoryEntry) browse(entry.path);
                else openFile(entry.path);
              }}
            >
              {directoryEntry ? <Folder size={15} /> : <File size={15} />}
              <Typography level="body-sm" noWrap>{entry.name || entry.path.split(/[\\/]/).pop()}</Typography>
              {directoryEntry ? (
                <ChevronRight size={13} />
              ) : (
                <Dropdown>
                  <MenuButton
                    slots={{ root: IconButton }}
                    slotProps={{
                      root: {
                        size: "sm",
                        variant: "plain",
                        tabIndex: -1,
                        onClick: (event) => event.stopPropagation(),
                      },
                    }}
                  >
                    <MoreHorizontal size={15} />
                  </MenuButton>
                  <Menu placement="bottom-end" size="sm">
                    <MenuItem
                      onClick={(event) => {
                        event.stopPropagation();
                        renameFile(entry);
                      }}
                    >
                      <Pencil size={14} />Rename
                    </MenuItem>
                    <MenuItem
                      color="danger"
                      onClick={(event) => {
                        event.stopPropagation();
                        deleteFile(entry);
                      }}
                    >
                      <Trash2 size={14} />Delete
                    </MenuItem>
                  </Menu>
                </Dropdown>
              )}
            </Box>
          );
        })}
      </Box>
    </Sheet>
  );
}

function Editor({
  tabs,
  activeKey,
  labels,
  select,
  close,
  update,
  save,
  addPreview,
  instanceNickname,
  planStatusForPath,
  onBuildPlanPath,
  openFile,
}: {
  tabs: Tab[];
  activeKey?: string;
  labels: Map<string, string>;
  select: (key: string) => void;
  close: (key: string) => void;
  update: (value: string) => void;
  save: () => void;
  addPreview: (path: string) => void;
  instanceNickname: string;
  planStatusForPath: (path: string) => import("./chat/planStatus").PlanBuildStatus;
  onBuildPlanPath: (path: string, sessionId?: string) => void;
  openFile: (path: string) => void;
}) {
  const active = tabs.find((tab) => tab.key === activeKey);
  return (
    <Box sx={{ minWidth: 0, flex: 1, height: "100%", display: "flex", flexDirection: "column" }}>
      {tabs.length > 0 && (
        <Box className="tab-strip">
          {tabs.map((tab) => (
            <Box key={tab.key} className={`file-tab ${tab.key === activeKey ? "active" : ""}`} onClick={() => select(tab.key)}>
              {tab.view === "preview" || tab.view === "plan" ? <Eye size={14} /> : <Code2 size={14} />}
              <Typography level="body-xs" noWrap>
                {labels.get(tab.path)}
                {tab.view === "preview" ? " · Preview" : tab.view === "plan" ? " · Plan" : ""}
              </Typography>
              {tab.dirty && <span className="dirty-dot" />}
              <IconButton size="sm" variant="plain" onClick={(event) => { event.stopPropagation(); close(tab.key); }}><X size={13} /></IconButton>
            </Box>
          ))}
        </Box>
      )}
      {active ? (
        <>
          <Box className="file-header">
            <Typography level="body-xs" noWrap>{active.absolutePath || active.path}</Typography>
            <Box className="file-actions">
              {active.path.toLowerCase().endsWith(".md") && active.view === "source" && (
                <Tooltip title="Open rendered preview"><IconButton size="sm" onClick={() => addPreview(active.path)}><Eye size={15} /></IconButton></Tooltip>
              )}
              {active.view === "source" && (
                <Tooltip title="Save file (Ctrl+S)"><IconButton size="sm" disabled={!active.dirty || active.loading} onClick={save}><Save size={15} /></IconButton></Tooltip>
              )}
            </Box>
          </Box>
          {active.loading ? (
            <Box className="centered"><CircularProgress size="md" /></Box>
          ) : active.view === "plan" ? (
            <PlanEditorView
              body={active.planBody || ""}
              todos={active.planTodos || []}
              status={planStatusForPath(active.absolutePath || active.path)}
              onBuild={() => onBuildPlanPath(active.absolutePath || active.path, active.planSessionId)}
              openFile={openFile}
            />
          ) : active.view === "preview" ? (
            <Box className="preview-scroll"><Markdown openFile={() => undefined}>{active.draft}</Markdown></Box>
          ) : (
            <Textarea
              className="code-editor"
              value={active.draft}
              onChange={(event) => update(event.target.value)}
              minRows={8}
              spellCheck={false}
            />
          )}
        </>
      ) : (
        <Box className="editor-welcome">
          <Box className="welcome-icon"><CursorMark size={26} /></Box>
          <Box className="welcome-title-group">
            <Typography level="title-lg" className="welcome-nickname">
              {instanceNickname || "Pantheon"}
            </Typography>
            <Typography level="title-sm" className="welcome-agent-label">
              Cursor
            </Typography>
          </Box>
          <Typography level="body-sm" className="welcome-cta">
            Open files and collaborate with Cursor in one workspace.
          </Typography>
        </Box>
      )}
    </Box>
  );
}

function hitlItemFingerprint(item: HitlItem): string {
  return JSON.stringify({
    breakpointId: item.breakpointId,
    title: item.title || "",
    message: item.message || item.description || "",
    kind: item.kind || item.type || "",
    options: item.options || item.payload?.options || [],
    questions: item.questions || item.payload?.questions || [],
  });
}

function hitlItemsEqual(previous: HitlItem[], next: HitlItem[]): boolean {
  return (
    previous.length === next.length &&
    previous.every((item, index) => hitlItemFingerprint(item) === hitlItemFingerprint(next[index]!))
  );
}

function HitlPanel({
  item,
  resolve,
}: {
  item: HitlItem;
  resolve: (resolution: unknown) => void;
}) {
  const payload = item.payload || {};
  const options = item.options || (Array.isArray(payload.options) ? (payload.options as Array<Record<string, unknown>>) : []);
  const questions = item.questions || (Array.isArray(payload.questions) ? (payload.questions as Array<Record<string, unknown>>) : []);
  const toolCall = toolCallFromHitlPayload(payload);
  const toolDetail = hitlToolDetail(toolCall);
  const message = item.message || item.description || resolveHitlMessage("", payload) || String(payload.description || "");
  const [answers, setAnswers] = useState<Record<string, string | string[]>>({});
  const optionValue = (option: Record<string, unknown>) => option.id ?? option.value ?? option.optionId;
  const optionText = (option: Record<string, unknown>) => String(option.label ?? option.name ?? option.title ?? optionValue(option) ?? "Option");
  return (
    <MotionSheet className="hitl-panel" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
      <Box className="hitl-heading">
        <Typography level="title-sm">{item.title || String(payload.title || "Cursor needs your input")}</Typography>
        <Chip size="sm" color="warning" variant="soft">{item.kind || item.type || "HITL"}</Chip>
      </Box>
      {message ? <Typography level="body-sm">{message}</Typography> : null}
      {toolDetail && toolDetail !== message ? (
        <Typography level="body-xs" sx={{ color: "neutral.400" }}>
          {toolDetail}
        </Typography>
      ) : null}
      {questions.map((question, index) => {
        const id = String(question.id ?? question.questionId ?? index);
        const choices = Array.isArray(question.options) ? (question.options as Array<Record<string, unknown>>) : [];
        const allowMultiple = Boolean(question.allowMultiple);
        return (
          <Box key={id}>
            <Typography level="body-xs">{String(question.prompt ?? question.question ?? question.label ?? id)}</Typography>
            {choices.length > 0 && allowMultiple ? (
              <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.75, mt: 0.75 }}>
                {choices.map((choice, choiceIndex) => {
                  const value = String(choice.id ?? choice.value ?? choice.optionId ?? choiceIndex);
                  const selectedValues = Array.isArray(answers[id]) ? answers[id] : [];
                  const selected = selectedValues.includes(value);
                  return (
                    <Button
                      key={value}
                      size="sm"
                      variant={selected ? "solid" : "outlined"}
                      onClick={() =>
                        setAnswers((current) => {
                          const existing = Array.isArray(current[id]) ? current[id] : [];
                          return {
                            ...current,
                            [id]: selected
                              ? existing.filter((item) => item !== value)
                              : [...existing, value],
                          };
                        })
                      }
                    >
                      {String(choice.label ?? choice.name ?? choice.title ?? value)}
                    </Button>
                  );
                })}
              </Box>
            ) : choices.length > 0 ? (
              <Select
                size="sm"
                value={typeof answers[id] === "string" ? answers[id] : null}
                placeholder="Choose an option"
                onChange={(_, value) => value !== null && setAnswers((current) => ({ ...current, [id]: value }))}
              >
                {choices.map((choice, choiceIndex) => {
                  const value = String(choice.id ?? choice.value ?? choice.optionId ?? choiceIndex);
                  return <Option key={value} value={value}>{String(choice.label ?? choice.name ?? choice.title ?? value)}</Option>;
                })}
              </Select>
            ) : (
              <Input size="sm" value={typeof answers[id] === "string" ? answers[id] : ""} onChange={(event) => setAnswers((value) => ({ ...value, [id]: event.target.value }))} />
            )}
          </Box>
        );
      })}
      <Box className="hitl-actions">
        {options.map((option, index) => (
          <Button
            key={String(optionValue(option) ?? index)}
            size="sm"
            onClick={() =>
              resolve(
                item.kind === "permission" || item.type === "permission"
                  ? { optionId: optionValue(option) }
                  : { optionId: optionValue(option), answers },
              )
            }
          >
            {optionText(option)}
          </Button>
        ))}
        {questions.length > 0 && options.length === 0 && (
          <>
            <Button size="sm" onClick={() => resolve({ answers })}>Submit answers</Button>
            <Button size="sm" variant="plain" onClick={() => resolve({ outcome: { outcome: "skipped", reason: "Skipped by operator" } })}>Skip</Button>
          </>
        )}
      </Box>
    </MotionSheet>
  );
}

function ChatOverlay({
  chat,
  composerKey,
  events,
  streamReady,
  running,
  creatingChat,
  capabilities,
  hitl,
  acpStatus,
  openFile,
  send,
  cancel,
  config,
  resolveHitl,
  searchFiles,
  planStatusFor,
  planTodosFor,
  onBuildPlan,
}: {
  chat?: Chat;
  composerKey: string;
  events: StreamEvent[];
  streamReady: boolean;
  running: boolean;
  creatingChat: boolean;
  capabilities: Capabilities;
  hitl?: HitlItem;
  acpStatus?: string;
  openFile: (path: string) => void;
  send: (prompt: string) => Promise<boolean>;
  cancel: () => void;
  config: (id: string, value: unknown) => void;
  resolveHitl: (resolution: unknown) => void;
  searchFiles: (query: string) => Promise<FileEntry[]>;
  planStatusFor: (event: StreamEvent) => import("./chat/planStatus").PlanBuildStatus;
  planTodosFor: (event: StreamEvent) => PlanTodo[] | undefined;
  onBuildPlan: (event: StreamEvent) => void;
}) {
  const prompt = useComposerDraftStore((state) => state.draftsByKey[composerKey] ?? "");
  const setDraft = useComposerDraftStore((state) => state.setDraft);
  const clearDraft = useComposerDraftStore((state) => state.clearDraft);
  const setPrompt = useCallback((text: string) => setDraft(composerKey, text), [composerKey, setDraft]);
  const [mentionResults, setMentionResults] = useState<FileEntry[]>([]);
  const [mentionQuery, setMentionQuery] = useState<string | null>(null);
  const [pickerKind, setPickerKind] = useState<"mention" | null>(null);
  const [pickerIndex, setPickerIndex] = useState(0);
  const [modelListboxOpen, setModelListboxOpen] = useState(false);
  const editorRef = useRef<ComposerEditorHandle>(null);
  const [composerShellEl, setComposerShellEl] = useState<HTMLDivElement | null>(null);
  const turns = useMemo(() => groupTranscript(events), [events]);
  const hasTranscript = turns.length > 0;
  const { virtuosoRef, isPinned, scrollToBottom, onAtBottomStateChange, followOutput } =
    usePinnedScroll(turns.length);
  const eventsFingerprintRef = useRef("");
  const chatId = chat?.id;

  useLayoutEffect(() => {
    eventsFingerprintRef.current = eventsScrollFingerprint(events);
    scrollToBottom({ force: true, behavior: "auto" });
    const raf = requestAnimationFrame(() => {
      scrollToBottom({ force: true, behavior: "auto" });
    });
    return () => cancelAnimationFrame(raf);
    // Intentionally only on chat enter / remount — not on every events tick.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- events snapshotted at enter
  }, [chatId, scrollToBottom]);

  useLayoutEffect(() => {
    if (!chatId || !hasTranscript) return;
    scrollToBottom({ force: true, behavior: "auto" });
    const raf = requestAnimationFrame(() => {
      scrollToBottom({ force: true, behavior: "auto" });
    });
    return () => cancelAnimationFrame(raf);
  }, [chatId, hasTranscript, scrollToBottom]);

  useEffect(() => {
    const previous = eventsFingerprintRef.current;
    const next = eventsScrollFingerprint(events);
    if (shouldAutoScrollOnEvents(previous, events, isPinned)) {
      scrollToBottom();
    }
    eventsFingerprintRef.current = next;
  }, [events, isPinned, scrollToBottom]);

  useEffect(() => {
    if (mentionQuery === null) {
      setMentionResults([]);
      setPickerKind((kind) => (kind === "mention" ? null : kind));
      return;
    }
    if (mentionQuery.length === 0) {
      setMentionResults([]);
      setPickerKind((kind) => (kind === "mention" ? null : kind));
      return;
    }
    const timer = window.setTimeout(() => {
      void searchFiles(mentionQuery)
        .then((results) => {
          setMentionResults(results);
          if (results.length > 0) {
            setPickerKind("mention");
            setPickerIndex(0);
          } else {
            setPickerKind((kind) => (kind === "mention" ? null : kind));
          }
        })
        .catch(() => {
          setMentionResults([]);
          setPickerKind((kind) => (kind === "mention" ? null : kind));
        });
    }, 180);
    return () => window.clearTimeout(timer);
  }, [mentionQuery, searchFiles]);

  const visibleMentions = mentionResults;
  const mentionMenuOpen = pickerKind === "mention" && visibleMentions.length > 0;
  const pickerOpen = mentionMenuOpen;
  const pickerLength = visibleMentions.length;

  const closePicker = useCallback((options?: { clearMention?: boolean }) => {
    setPickerKind(null);
    setPickerIndex(0);
    if (options?.clearMention !== false) {
      setMentionQuery(null);
    }
  }, []);

  const submitPrompt = useCallback(async () => {
    if (running || creatingChat) return;
    const text = editorRef.current?.getSerializedPrompt() ?? prompt.trim();
    if (!text) return;
    const sent = await send(text);
    if (!sent) return;
    // App intent: stay pinned through user-bubble layout growth.
    scrollToBottom({ force: true, behavior: "auto" });
    clearDraft(composerKey);
    closePicker();
  }, [clearDraft, closePicker, composerKey, creatingChat, prompt, running, scrollToBottom, send]);

  const handleComposerKeyDown = useCallback(
    (event: KeyboardEvent) => {
      const key = keyboardEventFrom(event);
      if (pickerOpen) {
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
          event.preventDefault();
          setPickerIndex((current) =>
            nextPickerIndex(current, pickerLength, event.key === "ArrowDown" ? "down" : "up"),
          );
          return true;
        }
        if (event.key === "Enter" && !event.shiftKey && !event.ctrlKey && !event.metaKey) {
          event.preventDefault();
          const entry = visibleMentions[pickerIndex];
          if (entry) editorRef.current?.insertMention(entry.path);
          closePicker();
          return true;
        }
        if (event.key === "Escape") {
          event.preventDefault();
          closePicker({ clearMention: false });
          return true;
        }
      }

      if (event.key === "Escape") {
        event.preventDefault();
        editorRef.current?.blur();
        return true;
      }
      if (isModeCycleShortcut(key)) {
        event.preventDefault();
        const next = cycleModeOption(capabilities.modes?.[0]);
        if (next) config(next.id, next.value);
        return true;
      }
      if (isModelPickerShortcut(key)) {
        if (!capabilities.models?.[0]?.options?.length) return false;
        event.preventDefault();
        setModelListboxOpen(true);
        return true;
      }
      if (isSendShortcut(key)) {
        event.preventDefault();
        void submitPrompt();
        return true;
      }
      return false;
    },
    [
      capabilities,
      closePicker,
      config,
      pickerIndex,
      pickerLength,
      pickerOpen,
      submitPrompt,
      visibleMentions,
    ],
  );

  const handleMentionQuery = useCallback((query: string | null) => {
    setMentionQuery(query);
  }, []);

  const sendAccent = modeAccent(capabilities);

  return (
    <MotionSheet
      role="region"
      aria-label="Chat"
      initial={false}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      sx={{
        position: "absolute",
        inset: 0,
        zIndex: 3,
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
        background:
          "radial-gradient(circle at 75% 0%, rgba(228, 228, 231, .08), transparent 42%), linear-gradient(145deg, rgba(18, 19, 25, .95), rgba(11, 12, 16, .91))",
        boxShadow: "inset 0 1px rgba(255, 255, 255, .045)",
        backdropFilter: "blur(30px) saturate(125%)",
      }}
    >
      {chat && streamReady && hasTranscript ? (
        <TranscriptView
          chatId={chat.id}
          events={events}
          running={running}
          openFile={openFile}
          planStatusFor={planStatusFor}
          planTodosFor={planTodosFor}
          onBuildPlan={onBuildPlan}
          virtuosoRef={virtuosoRef}
          followOutput={followOutput}
          onAtBottomStateChange={onAtBottomStateChange}
        />
      ) : (
        <Box
          className="messages"
          sx={{
            flex: 1,
            minHeight: 0,
            overflowY: "auto",
            overflowAnchor: "none",
            display: "flex",
            flexDirection: "column",
            scrollbarWidth: "thin",
            scrollbarColor: "#4a4e5a transparent",
          }}
        >
          <Box
            sx={{
              width: "100%",
              maxWidth: "64rem",
              mx: "auto",
              flex: 1,
              display: "flex",
              flexDirection: "column",
              gap: "10px",
              px: "1.5rem",
              py: "clamp(1.5rem, 4vw, 3.5rem)",
              "@media (max-width: 900px)": { px: "0.75rem" },
            }}
          >
            {chat && (!streamReady || (running && !hasTranscript)) && (
              <Box sx={{ m: "auto" }}><CircularProgress size="md" /></Box>
            )}
            {(!chat || (streamReady && !hasTranscript && !running)) && (
              <Box
                sx={{
                  m: "auto",
                  maxWidth: "32rem",
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "center",
                  gap: 1.5,
                  textAlign: "center",
                  py: 4,
                }}
              >
                <Sheet
                  variant="soft"
                  color="neutral"
                  sx={{
                    width: 52,
                    height: 52,
                    borderRadius: "lg",
                    display: "grid",
                    placeItems: "center",
                    bgcolor: "rgba(228, 228, 231, 0.08)",
                    boxShadow: "0 0 24px rgba(228, 228, 231, 0.12)",
                  }}
                >
                  <CursorMark size={28} />
                </Sheet>
                <Typography level="h3" sx={{ mt: 0.5, color: "#e6e7eb", fontWeight: 600 }}>
                  How can I help you today?
                </Typography>
                <Typography level="body-md" sx={{ color: "#8b8f9b", lineHeight: 1.5 }}>
                  Plan changes, build features, or ask about this workspace.
                </Typography>
              </Box>
            )}
          </Box>
        </Box>
      )}
      <Box
        sx={{
          flexShrink: 0,
          position: "relative",
          width: "100%",
          maxWidth: "64rem",
          mx: "auto",
          px: "1.5rem",
          pb: "clamp(1.25rem, 3vw, 2.5rem)",
          display: "flex",
          flexDirection: "column",
          gap: "8px",
          "@media (max-width: 900px)": { px: "0.75rem" },
        }}
      >
        {hitl && hitl.kind !== "plan" && hitl.type !== "plan" && (
          <HitlPanel key={hitl.breakpointId} item={hitl} resolve={resolveHitl} />
        )}
        <Box ref={setComposerShellEl} className="composer-input-shell">
          <PickerMenu
            open={mentionMenuOpen}
            anchorEl={composerShellEl}
            className="picker-menu mention-menu"
            items={visibleMentions.map((entry) => ({
              id: entry.path,
              label: entry.path,
              decorator: entry.isDirectory || entry.type === "directory" ? <Folder size={14} /> : <File size={14} />,
            }))}
            activeIndex={pickerIndex}
            onHighlight={setPickerIndex}
            onSelect={(item) => {
              editorRef.current?.insertMention(item.id);
              closePicker();
            }}
          />
          <Sheet
            className="composer-input"
            variant="outlined"
            onClick={() => editorRef.current?.focus()}
          >
            <ComposerEditor
              ref={editorRef}
              disabled={false}
              minRows={2}
              maxRows={7}
              placeholder="Plan, Build, @ for context"
              value={prompt}
              onChange={setPrompt}
              onMentionQuery={handleMentionQuery}
              onKeyDown={handleComposerKeyDown}
            />
          </Sheet>
        </Box>
        <Box className="composer-toolbar">
          {acpStatus && !acpStatus.startsWith("ready") && (
            <Typography level="body-xs" className="composer-status">Cursor ACP: {acpStatus}</Typography>
          )}
          <Box className="config-menus">
            <ConfigPickers
              capabilities={capabilities}
              disabled={false}
              change={config}
              modelListboxOpen={modelListboxOpen}
              onModelListboxOpenChange={setModelListboxOpen}
            />
          </Box>
          {running ? (
            <Tooltip title="Stop"><IconButton color="danger" variant="soft" size="sm" onClick={cancel}><CircleStop size={16} /></IconButton></Tooltip>
          ) : (
            <Tooltip title="Send (Ctrl+Enter)" disableFocusListener disableTouchListener>
              <span>
                <IconButton
                  variant="solid"
                  size="sm"
                  className={`composer-send mode-${sendAccent}`}
                  disabled={running || creatingChat || !prompt.trim()}
                  onClick={() => void submitPrompt()}
                  sx={modeSendSx(sendAccent)}
                >
                  <Send size={16} />
                </IconButton>
              </span>
            </Tooltip>
          )}
        </Box>
      </Box>
    </MotionSheet>
  );
}

export default function App() {
  const narrow = useNarrowViewport();
  const sidebarLayout: SidebarLayout = narrow ? "drawer" : "docked";
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [chats, setChats] = useState<Chat[]>([]);
  const [activeChatId, setActiveChatId] = useState<string>();
  const activeChatIdRef = useRef<string>();
  activeChatIdRef.current = activeChatId;
  /** Bumped when re-selecting the already-active chat so idle load/transcript rebinds. */
  const [chatBindGeneration, setChatBindGeneration] = useState(0);
  const [streamReadyChatId, setStreamReadyChatId] = useState<string>();
  const [creatingChat, setCreatingChat] = useState(false);
  const [draftSessionId, setDraftSessionId] = useState<string>();
  const draftSessionIdRef = useRef<string>();
  draftSessionIdRef.current = draftSessionId;
  const draftCreatingRef = useRef(false);
  const promotingRef = useRef(false);
  const [chatLoading, setChatLoading] = useState(true);
  const [events, setEvents] = useState<Record<string, StreamEvent[]>>({});
  const [runningChatId, setRunningChatId] = useState<string | null>(null);
  const [capabilities, setCapabilities] = useState<Capabilities>({});
  const [acpStatus, setAcpStatus] = useState<string>("ready");
  const [cursorSetup, setCursorSetup] = useState<CursorSetup | null>(null);
  const [setupBusy, setSetupBusy] = useState(false);
  const [setupError, setSetupError] = useState<string | null>(null);
  const [setupLoaded, setSetupLoaded] = useState(false);
  const setupReady = isCursorSetupReady(cursorSetup);
  const [instanceNickname, setInstanceNickname] = useState<string>("");
  const [hitl, setHitl] = useState<HitlItem[]>([]);
  const [focusedHitlId] = useState<string | undefined>(() => {
    if (typeof window === "undefined") return undefined;
    const fromQuery = new URLSearchParams(window.location.search).get("hitl") || undefined;
    return fromQuery || window.__PANTHEON__?.hitl?.focusedBreakpointId;
  });
  const [plansByUri, setPlansByUri] = useState<Record<string, PlanRecord>>({});
  const buildingPlanKeyRef = useRef<string | null>(null);
  const latestPlanKeyByChatRef = useRef<Map<string, string>>(new Map());

  const rememberPlanLink = useCallback((chatId: string, event: StreamEvent) => {
    const key = planEventKey(event);
    if (!key) return;
    latestPlanKeyByChatRef.current.set(chatId, key);
    const todos = normalizePlanTodos(event.todos);
    setPlansByUri((store) =>
      upsertPlanRecord(store, key, {
        planUri: event.planUri || event.path,
        name: typeof event.name === "string" ? event.name : undefined,
        overview: typeof event.overview === "string" ? event.overview : undefined,
        ...(todos ? { todos } : {}),
      }),
    );
  }, []);
  const [entries, setEntries] = useState<FileEntry[]>([]);
  const [filesLoading, setFilesLoading] = useState(true);
  const [directory, setDirectory] = useState("");
  const [fileQuery, setFileQuery] = useState("");
  const [tabs, setTabs] = useState<Tab[]>([]);
  const [activeTab, setActiveTab] = useState<string>();
  const [explorerDialog, setExplorerDialog] = useState<ExplorerDialog | null>(null);
  const [explorerBusy, setExplorerBusy] = useState(false);
  const [leftOpen, setLeftOpen] = useState(false);
  const [rightOpen, setRightOpen] = useState(false);
  const [chatOpen, setChatOpen] = useState(true);
  const fileSearchRef = useRef<HTMLInputElement>(null);
  const chatNavRef = useRef<ChatSidebarHandle>(null);
  const leftOpenRef = useRef(leftOpen);
  leftOpenRef.current = leftOpen;
  const rightOpenRef = useRef(rightOpen);
  rightOpenRef.current = rightOpen;
  const narrowRef = useRef(narrow);
  narrowRef.current = narrow;
  const toastCounter = useRef(0);
  const prevChatIdRef = useRef<string>();
  const prevRightOpenRef = useRef(false);
  const runningStartedRef = useRef<number | null>(null);
  /** At most one turn SSE AbortController per chat. */
  const turnStreamRef = useRef<Map<string, AbortController>>(new Map());
  const turnTerminalSeenRef = useRef<Map<string, boolean>>(new Map());
  /** Optimistic mode until setMode/setConfig snapshot ack; then agent updates may win. */
  const pendingModeIdRef = useRef<string | undefined>(undefined);

  const applySessionCapabilities = useCallback((state: Parameters<typeof capabilitiesFromSession>[0], options?: { seedUserMode?: boolean }) => {
    const caps = capabilitiesFromSession(state);
    if (options?.seedUserMode) {
      pendingModeIdRef.current = undefined;
      setCapabilities((previous) => coalesceCapabilities(previous, caps));
      return;
    }
    const withPending = capabilitiesWithPendingMode(caps, pendingModeIdRef.current);
    if (hasPickerOptions(caps)) {
      pendingModeIdRef.current = undefined;
    }
    setCapabilities((previous) => coalesceCapabilities(previous, withPending));
  }, []);

  const applyStreamCapabilities = useCallback((state: Parameters<typeof capabilitiesFromSession>[0]) => {
    const caps = capabilitiesFromSession(state);
    const pending = pendingModeIdRef.current;
    const next = pending
      ? capabilitiesWithPendingMode(caps, pending)
      : caps;
    // Clear pending once the stream reports the same mode (ack) or options vanished.
    if (pending && modeIdFromCapabilities(caps) === pending) {
      pendingModeIdRef.current = undefined;
    }
    setCapabilities((previous) => coalesceCapabilities(previous, next));
  }, []);

  const notify = useCallback((error: unknown) => {
    const id = ++toastCounter.current;
    setToasts((value) => [...value, { id, message: errorText(error) }]);
    window.setTimeout(() => setToasts((value) => value.filter((item) => item.id !== id)), 30_000);
  }, []);
  const dismissToast = useCallback((id: number) => setToasts((value) => value.filter((item) => item.id !== id)), []);

  const abortTurnStream = useCallback((chatId: string) => {
    const controller = turnStreamRef.current.get(chatId);
    if (!controller) return;
    controller.abort();
    turnStreamRef.current.delete(chatId);
  }, []);

  const attachTurnStream = useCallback((chatId: string) => {
    abortTurnStream(chatId);
    const controller = new AbortController();
    turnStreamRef.current.set(chatId, controller);
    turnTerminalSeenRef.current.set(chatId, false);
    let replayBuffer: StreamEvent[] = [];
    let streamLive = false;

    void streamEvents(
      chatId,
      (event) => {
        if (controller.signal.aborted) return;
        if (event.type === "ping") return;
        if (event.type === "stream_ready") {
          const replay = replayBuffer;
          replayBuffer = [];
          streamLive = true;
          setEvents((value) => ({
            ...value,
            [chatId]: applyStreamReplay(value[chatId] || [], replay),
          }));
          for (const item of replay) {
            if (item.type === "plan_link" || item.type === "plan_card") {
              rememberPlanLink(chatId, item);
            }
          }
          return;
        }
        if (event.type === "hitl") {
          const item = hitlFromStream(event);
          // Plans are transcript cards, not footer HITL.
          if (item && item.kind !== "plan") {
            setHitl((previous) => {
              const without = previous.filter((entry) => entry.breakpointId !== item.breakpointId);
              return [...without, item];
            });
          }
          return;
        }
        if (event.type === "plan_link" || event.type === "plan_card") {
          rememberPlanLink(chatId, event);
        }
        if (event.type === "todos") {
          const key =
            latestPlanKeyByChatRef.current.get(chatId) || buildingPlanKeyRef.current;
          const todos = normalizePlanTodos(event.todos);
          if (key && todos) {
            setPlansByUri((store) => upsertPlanRecord(store, key, { todos }));
            setTabs((value) =>
              value.map((tab) => {
                const tabKey = tab.absolutePath || tab.path;
                return tabKey === key || tab.path === key
                  ? { ...tab, planTodos: todos }
                  : tab;
              }),
            );
          }
        }
        if (!streamLive) {
          if (event.type !== "config") {
            replayBuffer = appendStreamEvent(replayBuffer, event);
          }
          if (event.type === "config") {
            applyStreamCapabilities(event);
          }
          return;
        }
        if (event.type !== "config") {
          setEvents((value) => {
            const current = value[chatId] || [];
            if (shouldSkipDuplicateUserMessage(current, event)) {
              return value;
            }
            return {
              ...value,
              [chatId]: appendStreamEvent(current, event),
            };
          });
        }
        if (event.type === "config") {
          applyStreamCapabilities(event);
        }
        if (isTerminalStreamEvent(event.type)) {
          turnTerminalSeenRef.current.set(chatId, true);
          const buildingKey = buildingPlanKeyRef.current;
          if (buildingKey) {
            setPlansByUri((store) => upsertPlanRecord(store, buildingKey, { status: "built" }));
            buildingPlanKeyRef.current = null;
          }
          setRunningChatId((current) => (current === chatId ? null : current));
          runningStartedRef.current = null;
          abortTurnStream(chatId);
        }
      },
      controller.signal,
    )
      .then(() => {
        if (controller.signal.aborted) return;
        // Expected EOF after terminal; unexpected if turn still thought live.
        if (!turnTerminalSeenRef.current.get(chatId)) {
          setRunningChatId((current) => (current === chatId ? null : current));
          runningStartedRef.current = null;
          notify(new Error("Event stream closed"));
        }
        turnStreamRef.current.delete(chatId);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof HttpError && error.status === 404) return;
        if (!turnTerminalSeenRef.current.get(chatId)) {
          setRunningChatId((current) => (current === chatId ? null : current));
          runningStartedRef.current = null;
          notify(error);
        }
        turnStreamRef.current.delete(chatId);
      });
  }, [abortTurnStream, applyStreamCapabilities, notify, rememberPlanLink]);

  const openRight = useCallback(() => {
    setRightOpen(true);
    if (narrowRef.current) setLeftOpen(false);
  }, []);
  const toggleLeft = useCallback(() => {
    setLeftOpen((value) => {
      const next = !value;
      if (next && narrowRef.current) setRightOpen(false);
      return next;
    });
  }, []);
  const toggleRight = useCallback(() => {
    setRightOpen((value) => {
      const next = !value;
      if (next && narrowRef.current) setLeftOpen(false);
      return next;
    });
  }, []);
  const abandonDraft = useCallback(() => {
    if (promotingRef.current) return;
    const sessionId = draftSessionIdRef.current;
    if (!sessionId) return;
    setDraftSessionId(undefined);
    void api.deleteDraft(sessionId).catch(() => {});
  }, []);

  const selectChat = useCallback((id: string) => {
    if (!id) return;
    abandonDraft();
    if (id === activeChatIdRef.current) {
      setChatBindGeneration((value) => value + 1);
    } else {
      setActiveChatId(id);
    }
    if (narrowRef.current) setLeftOpen(false);
  }, [abandonDraft]);

  const refreshChats = useCallback(async () => {
    setChatLoading(true);
    try {
      const value = sortChatsByUpdatedAt(await api.listChats());
      setChats(value);
      setActiveChatId((current) =>
        nextActiveChatId({
          current,
          chatIds: value.map((chat) => chat.id).filter(Boolean),
          draftSessionId: draftSessionIdRef.current,
        }),
      );
    } catch (error) { notify(error); } finally { setChatLoading(false); }
  }, [notify]);
  const browse = useCallback(async (path = "") => {
    setFilesLoading(true);
    setFileQuery("");
    try { setEntries(await api.listDir(path)); setDirectory(path); } catch (error) { notify(error); } finally { setFilesLoading(false); }
  }, [notify]);
  useEffect(() => {
    if (!setupReady) return;
    void refreshChats();
    void browse();
  }, [browse, refreshChats, setupReady]);

  useEffect(() => {
    if (setupReady) return;
    let cancelled = false;
    const pollSetup = async () => {
      try {
        const body = await api.getCursorSetup();
        if (cancelled) return;
        setCursorSetup(body);
        setSetupLoaded(true);
        if (body.runtime === "ready" && body.auth === "ready") {
          setSetupError(null);
        }
      } catch (error) {
        if (!cancelled) {
          setSetupLoaded(true);
          setSetupError(error instanceof Error ? error.message : String(error));
        }
      }
    };
    void pollSetup();
    const timer = window.setInterval(() => {
      if (cancelled) return;
      void pollSetup();
    }, 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [setupReady]);

  useEffect(() => {
    if (rightOpen && !prevRightOpenRef.current && !fileQuery) void browse(directory);
    prevRightOpenRef.current = rightOpen;
  }, [rightOpen, browse, directory, fileQuery]);

  useEffect(() => {
    if (!rightOpen || fileQuery) return;
    const refresh = () => void browse(directory);
    window.addEventListener("focus", refresh);
    return () => window.removeEventListener("focus", refresh);
  }, [rightOpen, browse, directory, fileQuery]);

  // Idle chat: load session first (fills retained history), then transcript snapshot.
  // SSE only when running hint or after prompt.
  useEffect(() => {
    if (!activeChatId) {
      if (!draftSessionIdRef.current) {
        pendingModeIdRef.current = undefined;
        setCapabilities({});
      }
      setStreamReadyChatId(undefined);
      return;
    }
    const chatId = activeChatId;
    const previousChatId = prevChatIdRef.current;
    if (previousChatId && previousChatId !== chatId) {
      abortTurnStream(previousChatId);
      // Drop pending mode when switching chats; keep it across draft→chat promote.
      if (!promotingRef.current) {
        pendingModeIdRef.current = undefined;
      }
    }
    setStreamReadyChatId(undefined);
    if (previousChatId !== chatId) {
      setEvents((value) => eventsForChatTransition(value, chatId));
      prevChatIdRef.current = chatId;
    }
    const controller = new AbortController();
    void (async () => {
      try {
        const state = await api.loadChat(chatId);
        if (controller.signal.aborted || activeChatIdRef.current !== chatId) return;
        // Seed once per chat bind; keep pending optimistic mode across draft promote.
        if (pendingModeIdRef.current) {
          applySessionCapabilities(state);
        } else {
          applySessionCapabilities(state, { seedUserMode: true });
        }
      } catch (error) {
        if (controller.signal.aborted || activeChatIdRef.current !== chatId) return;
        if (!(error instanceof Error && /not found/i.test(error.message))) {
          notify(error);
        }
      }
      try {
        const transcript = await api.getTranscript(chatId);
        if (controller.signal.aborted || activeChatIdRef.current !== chatId) return;
        const remote = Array.isArray(transcript.events) ? transcript.events : [];
        // Merge so a trailing optimistic user (draft→chat first send) is not wiped
        // when REST returns [] before ACP echoes the prompt.
        setEvents((value) => ({
          ...value,
          [chatId]: applyStreamReplay(value[chatId] || [], remote),
        }));
        for (const event of remote) {
          if (event.type === "plan_link" || event.type === "plan_card") {
            rememberPlanLink(chatId, event);
          }
        }
        setStreamReadyChatId(chatId);
        if (transcript.running) {
          setRunningChatId(chatId);
          // sendToChat may already have attached the turn stream; do not abort it.
          if (!turnStreamRef.current.has(chatId)) {
            attachTurnStream(chatId);
          }
        }
      } catch (error: unknown) {
        if (controller.signal.aborted || activeChatIdRef.current !== chatId) return;
        if (error instanceof Error && /not found/i.test(error.message)) return;
        notify(error);
        setStreamReadyChatId(chatId);
      }
    })();
    return () => {
      controller.abort();
    };
  }, [
    activeChatId,
    chatBindGeneration,
    abortTurnStream,
    applySessionCapabilities,
    attachTurnStream,
    notify,
    rememberPlanLink,
  ]);

  useEffect(() => {
    return () => {
      for (const chatId of [...turnStreamRef.current.keys()]) {
        abortTurnStream(chatId);
      }
    };
  }, [abortTurnStream]);

  useEffect(() => {
    let cancelled = false;
    const pollHealth = async () => {
      try {
        const bootstrap = window.__PANTHEON__;
        if (!bootstrap?.proxyBasePath) return;
        const origin = bootstrap.hubBaseUrl || window.location.origin;
        const response = await fetch(new URL(`${bootstrap.proxyBasePath.replace(/\/$/, "")}/api/v1/health`, origin), {
          headers: {
            "X-Pantheon-Mfe-Session": bootstrap.mfeSession,
          },
        });
        if (!response.ok) return;
        const body = (await response.json()) as {
          status?: string;
          instanceNickname?: string;
          acp?: { status?: string; detail?: string; promptActive?: boolean };
        };
        if (cancelled) return;
        if (body.instanceNickname) {
          setInstanceNickname(body.instanceNickname);
        }
        const detail = body.acp?.detail ? `: ${body.acp.detail}` : "";
        const active = body.acp?.promptActive ? " (prompt active)" : "";
        setAcpStatus(`${body.acp?.status || body.status || "unknown"}${detail}${active}`);
      } catch {
        if (!cancelled) setAcpStatus("unreachable");
      }
    };
    void pollHealth();
    const timer = window.setInterval(() => void pollHealth(), 15_000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, []);

  useEffect(() => {
    if (!runningChatId) return;
    runningStartedRef.current = Date.now();
    const chatId = runningChatId;
    const timer = window.setTimeout(() => {
      setRunningChatId((current) => (current === chatId ? null : current));
      runningStartedRef.current = null;
      setEvents((value) => ({
        ...value,
        [chatId]: appendStreamEvent(value[chatId] || [], {
          type: "error",
          content: "Prompt timed out. Try Cancel or send a new message.",
        }),
      }));
    }, 15 * 60_000);
    return () => window.clearTimeout(timer);
  }, [runningChatId]);

  useEffect(() => {
    let cancelled = false;
    let reported = false;
    const poll = async () => {
      try {
        const value = await api.activeHitl();
        reported = false;
        if (!cancelled) {
          setHitl((previous) => (hitlItemsEqual(previous, value) ? previous : value));
        }
      } catch (error) {
        if (!cancelled && !reported) { reported = true; notify(error); }
      }
    };
    void poll();
    const timer = window.setInterval(() => void poll(), 2000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, [notify]);

  const searchSidebar = useCallback((query: string) => {
    setFileQuery(query);
    if (!query.trim()) { void browse(directory); return; }
    setFilesLoading(true);
    void Promise.all([api.listFiles(), api.searchFiles(query)])
      .then(([files, matches]) => {
        const byPath = new Map<string, FileEntry>();
        for (const entry of [...files.filter((file) => file.path.toLowerCase().includes(query.toLowerCase())), ...matches]) byPath.set(entry.path, entry);
        setEntries([...byPath.values()].sort(byDotThenPath));
      })
      .catch(notify).finally(() => setFilesLoading(false));
  }, [browse, directory, notify]);
  const searchMention = useCallback(async (query: string) => {
    const files = await api.searchPaths(query);
    return withDirectoryCandidates(files).sort(byDotThenPath);
  }, []);

  const openFile = useCallback(async (rawPath: string, view: "source" | "preview" | "plan" = "source") => {
    const path = normalizePath(rawPath);
    const asPlan = view === "plan" || isCursorPlanPath(path);
    const resolvedView: Tab["view"] = asPlan ? "plan" : view === "preview" ? "preview" : "source";
    const key = `${path}::${resolvedView}`;
    setActiveTab(key);
    if (tabs.some((tab) => tab.key === key)) return;
    setTabs((value) => [
      ...value,
      { key, path, content: "", draft: "", dirty: false, loading: true, view: resolvedView },
    ]);
    try {
      if (asPlan && isOutsideWorkspacePlanPath(path)) {
        const file = await api.readPlan(path);
        const absolutePath = file.absolutePath || file.path || path;
        const parsed = parsePlanMarkdown(file.content);
        const todos =
          normalizePlanTodos(file.todos) ||
          parsed.todos ||
          [];
        setTabs((value) =>
          value.map((tab) =>
            tab.key === key
              ? {
                  ...tab,
                  ...file,
                  absolutePath,
                  key,
                  path: absolutePath,
                  draft: file.content,
                  dirty: false,
                  loading: false,
                  view: "plan",
                  planBody: file.body || parsed.body,
                  planTodos: todos,
                  planSessionId: file.sessionId || parsed.sessionId,
                }
              : tab,
          ),
        );
        if (absolutePath) {
          setPlansByUri((store) =>
            upsertPlanRecord(store, absolutePath, {
              planUri: absolutePath,
              name: file.name || parsed.name,
              todos,
            }),
          );
        }
        return;
      }
      const file = await api.readFile(path);
      const workspace = chats.find((chat) => chat.id === activeChatId)?.workspace;
      const absolutePath =
        file.absolutePath || (workspace ? `${workspace.replace(/[\\/]$/, "")}/${path}` : path);
      if (asPlan) {
        const parsed = parsePlanMarkdown(file.content);
        setTabs((value) =>
          value.map((tab) =>
            tab.key === key
              ? {
                  ...tab,
                  ...file,
                  absolutePath,
                  key,
                  path,
                  draft: file.content,
                  dirty: false,
                  loading: false,
                  view: "plan",
                  planBody: parsed.body,
                  planTodos: parsed.todos,
                  planSessionId: parsed.sessionId,
                }
              : tab,
          ),
        );
        return;
      }
      setTabs((value) =>
        value.map((tab) =>
          tab.key === key
            ? { ...tab, ...file, absolutePath, key, path, draft: file.content, dirty: false, loading: false, view: resolvedView }
            : tab,
        ),
      );
    } catch (error) {
      setTabs((value) => value.filter((tab) => tab.key !== key));
      setActiveTab((value) => (value === key ? undefined : value));
      notify(error);
    }
  }, [activeChatId, chats, notify, tabs]);

  const openFileFromExplorer = useCallback((path: string) => {
    if (narrowRef.current) setRightOpen(false);
    void openFile(path);
  }, [openFile]);

  const labels = useMemo(() => smartLabels([...new Set(tabs.map((tab) => tab.path))]), [tabs]);
  const active = tabs.find((tab) => tab.key === activeTab);
  const closeTab = (key: string) => {
    const index = tabs.findIndex((tab) => tab.key === key);
    const next = tabs.filter((tab) => tab.key !== key);
    setTabs(next);
    if (activeTab === key) setActiveTab(next[Math.max(0, index - 1)]?.key);
  };
  const updateDraft = (draft: string) => setTabs((value) => value.map((tab) => tab.key === activeTab ? { ...tab, draft, dirty: draft !== tab.content } : tab));
  const saveFile = useCallback(async () => {
    if (!active || active.view !== "source") return;
    try {
      const saved = await api.writeFile(active.path, active.draft);
      setTabs((value) => value.map((tab) => tab.path === active.path ? { ...tab, ...saved, content: active.draft, draft: active.draft, dirty: false } : tab));
      if (rightOpen && !fileQuery) void browse(directory);
    } catch (error) { notify(error); }
  }, [active, browse, directory, fileQuery, notify, rightOpen]);
  const refreshExplorer = () => {
    if (fileQuery.trim()) searchSidebar(fileQuery);
    else void browse(directory);
  };

  const submitCreateExplorerFile = async (name: string) => {
    if (fileQuery || explorerBusy) return;
    if (!isValidFileName(name)) {
      notify(new Error("Enter a file name in the current folder (no path separators)"));
      return;
    }
    const trimmed = name.trim();
    const path = normalizePath(directory ? `${directory}/${trimmed}` : trimmed);
    setExplorerBusy(true);
    try {
      await api.writeFile(path, "");
      setExplorerDialog(null);
      await openFile(path);
      void browse(directory);
    } catch (error) {
      notify(error);
    } finally {
      setExplorerBusy(false);
    }
  };

  const submitRenameExplorerFile = async (name: string) => {
    if (!explorerDialog || explorerDialog.kind !== "rename" || explorerBusy) return;
    const entry = explorerDialog.entry;
    if (entry.type === "directory" || entry.isDirectory) return;
    if (!isValidFileName(name)) {
      notify(new Error("Enter a file name in the current folder (no path separators)"));
      return;
    }
    const trimmed = name.trim();
    const parent = parentDirectory(entry.path);
    const toPath = normalizePath(parent ? `${parent}/${trimmed}` : trimmed);
    if (toPath === normalizePath(entry.path)) {
      setExplorerDialog(null);
      return;
    }
    setExplorerBusy(true);
    try {
      await api.renameFile(entry.path, toPath);
      const fromPath = normalizePath(entry.path);
      setTabs((value) =>
        value.map((tab) =>
          tab.path === fromPath
            ? { ...tab, path: toPath, key: `${toPath}::${tab.view}` }
            : tab,
        ),
      );
      setActiveTab((current) => {
        if (!current) return current;
        if (current === `${fromPath}::source`) return `${toPath}::source`;
        if (current === `${fromPath}::preview`) return `${toPath}::preview`;
        return current;
      });
      setExplorerDialog(null);
      refreshExplorer();
    } catch (error) {
      notify(error);
    } finally {
      setExplorerBusy(false);
    }
  };

  const submitDeleteExplorerFile = async () => {
    if (!explorerDialog || explorerDialog.kind !== "delete" || explorerBusy) return;
    const entry = explorerDialog.entry;
    if (entry.type === "directory" || entry.isDirectory) return;
    setExplorerBusy(true);
    try {
      await api.deleteFile(entry.path);
      const next = tabs.filter((tab) => tab.path !== entry.path);
      setTabs(next);
      if (activeTab && !next.some((tab) => tab.key === activeTab)) {
        setActiveTab(next[Math.max(0, next.length - 1)]?.key);
      }
      setExplorerDialog(null);
      refreshExplorer();
    } catch (error) {
      notify(error);
    } finally {
      setExplorerBusy(false);
    }
  };
  const startDraft = useCallback(async () => {
    if (draftCreatingRef.current) return;
    draftCreatingRef.current = true;
    const previousDraft = draftSessionIdRef.current;
    setActiveChatId(undefined);
    setChatOpen(true);
    try {
      if (previousDraft) {
        setDraftSessionId(undefined);
        void api.deleteDraft(previousDraft).catch(() => {});
      }
      const state = await api.createDraft();
      const sessionId = typeof state.sessionId === "string" ? state.sessionId : undefined;
      setDraftSessionId(sessionId);
      applySessionCapabilities(state, { seedUserMode: true });
    } catch (error) {
      notify(error);
    } finally {
      draftCreatingRef.current = false;
    }
  }, [applySessionCapabilities, notify]);

  // Only auto-open a draft when the instance has zero chats (never steal focus from history).
  useEffect(() => {
    if (
      !shouldAutoStartDraft({
        chatLoading,
        chatCount: chats.length,
        draftSessionId,
        draftCreating: draftCreatingRef.current,
      })
    ) {
      return;
    }
    void startDraft();
  }, [chatLoading, chats.length, draftSessionId, startDraft]);

  const renameChat = async (chat: Chat) => {
    const title = window.prompt("Rename chat", chat.title);
    if (!title?.trim()) return;
    try {
      const updated = await api.renameChat(chat.id, title.trim());
      setChats((value) => sortChatsByUpdatedAt(value.map((item) => item.id === chat.id ? { ...item, ...updated, title: title.trim() } : item)));
    } catch (error) { notify(error); }
  };
  const deleteChat = async (chat: Chat) => {
    if (!window.confirm(`Delete "${chat.title}"?`)) return;
    const remainingIds = chats.filter((item) => item.id !== chat.id).map((item) => item.id).filter(Boolean);
    useComposerDraftStore.getState().clearDraft(chat.id);
    setChats((value) => value.filter((item) => item.id !== chat.id));
    setHitl((value) =>
      value.filter((item) => item.chatId !== chat.id && item.sessionId !== chat.sessionId),
    );
    if (activeChatId === chat.id) {
      const nextId = nextActiveChatId({
        current: undefined,
        chatIds: remainingIds,
        draftSessionId: draftSessionIdRef.current,
      });
      setActiveChatId(nextId);
      setRunningChatId((current) => (current === chat.id ? null : current));
      setStreamReadyChatId((current) => (current === chat.id ? undefined : current));
      setEvents((value) => {
        const { [chat.id]: _removed, ...remaining } = value;
        return remaining;
      });
    }
    try { await api.deleteChat(chat.id); } catch (error) { notify(error); }
  };
  const sendToChat = useCallback(async (chatId: string, prompt: string): Promise<boolean> => {
    const nextTitle = titleFromPrompt(prompt);
    setChats((value) =>
      sortChatsByUpdatedAt(
        value.map((chat) =>
          chat.id === chatId
            ? {
                ...chat,
                updatedAt: new Date().toISOString(),
                ...(isDefaultChatTitle(chat.title) ? { title: nextTitle } : {}),
              }
            : chat,
        ),
      ),
    );
    const clientId = crypto.randomUUID();
    setEvents((value) => ({
      ...value,
      [chatId]: appendStreamEvent(value[chatId] || [], {
        type: "message",
        role: "user",
        text: prompt,
        id: clientId,
      }),
    }));
    setRunningChatId(chatId);
    try {
      await api.prompt(chatId, prompt);
      attachTurnStream(chatId);
      return true;
    } catch (error) {
      if (error instanceof HttpError && error.status === 409) {
        // Single active prompt — reattach turn stream; do not stack prompts.
        attachTurnStream(chatId);
        return true;
      }
      notify(error);
      setRunningChatId((current) => (current === chatId ? null : current));
      return false;
    }
  }, [attachTurnStream, notify]);
  const send = useCallback(async (prompt: string): Promise<boolean> => {
    if (!prompt || creatingChat) return false;
    if (activeChatId) return sendToChat(activeChatId, prompt);

    setCreatingChat(true);
    promotingRef.current = true;
    try {
      const draft = draftSessionIdRef.current;
      const chat = draft ? await api.promoteDraft(draft) : await api.createChat();
      if (!chat.id) throw new Error("Promoted chat is missing an id");
      setDraftSessionId(undefined);
      setChats((value) => sortChatsByUpdatedAt([chat, ...value]));
      setActiveChatId(chat.id);
      return await sendToChat(chat.id, prompt);
    } catch (error) {
      notify(error);
      return false;
    } finally {
      promotingRef.current = false;
      setCreatingChat(false);
    }
  }, [activeChatId, creatingChat, notify, sendToChat]);
  const cancel = async () => {
    if (!activeChatId) return;
    const chatId = activeChatId;
    try {
      await api.cancel(chatId);
      turnTerminalSeenRef.current.set(chatId, true);
      abortTurnStream(chatId);
      setRunningChatId((current) => (current === chatId ? null : current));
      runningStartedRef.current = null;
      setEvents((value) => ({
        ...value,
        [chatId]: appendStreamEvent(value[chatId] || [], {
          type: "stop",
          reason: "cancelled",
        }),
      }));
    } catch (error) { notify(error); }
  };
  const applyOptimisticConfig = (id: string, value: unknown) => {
    const patch = (list?: Capabilities["models"]) =>
      list?.map((option) => (option.id === id ? { ...option, currentValue: value } : option));
    setCapabilities((current) => ({
      ...current,
      models: patch(current.models) ?? current.models,
      modes: patch(current.modes) ?? current.modes,
    }));
  };
  const setConfig = async (id: string, value: unknown) => {
    const previous = capabilities;
    const previousPendingMode = pendingModeIdRef.current;
    const draft = draftSessionIdRef.current;
    const modeChange = isModeConfigId(id);
    if (!activeChatId) {
      if (!draft) return;
      applyOptimisticConfig(id, value);
      if (modeChange) pendingModeIdRef.current = String(value);
      try {
        const state =
          id === "__mode" || id === "mode"
            ? await api.setDraftMode(draft, String(value))
            : await api.setDraftConfig(draft, id, value);
        applySessionCapabilities(state);
      } catch (error) {
        pendingModeIdRef.current = previousPendingMode;
        setCapabilities(previous);
        notify(error);
      }
      return;
    }
    applyOptimisticConfig(id, value);
    if (modeChange) pendingModeIdRef.current = String(value);
    try {
      const state =
        id === "__mode" || id === "mode"
          ? await api.setMode(activeChatId, String(value))
          : await api.setConfig(activeChatId, id, value);
      applySessionCapabilities(state);
    } catch (error) {
      pendingModeIdRef.current = previousPendingMode;
      setCapabilities(previous);
      notify(error);
    }
  };
  const activeChat = chats.find((chat) => chat.id === activeChatId);
  const activeHitl = useMemo(() => {
    const item = hitlForChat(hitl, activeChat, focusedHitlId);
    if (item && (item.kind === "plan" || item.type === "plan")) return undefined;
    return item;
  }, [hitl, activeChat, focusedHitlId]);
  const hitlChatIds = useMemo(
    () => chatIdsWithHitl(hitl.filter((item) => item.kind !== "plan" && item.type !== "plan"), chats),
    [hitl, chats],
  );
  const planStatusFor = useCallback(
    (event: StreamEvent) => {
      const key = planEventKey(event);
      if (!key) return "open" as const;
      return plansByUri[key]?.status || "open";
    },
    [plansByUri],
  );
  const planTodosFor = useCallback(
    (event: StreamEvent) => {
      const key = planEventKey(event);
      if (key && plansByUri[key]?.todos?.length) return plansByUri[key].todos;
      return normalizePlanTodos(event.todos);
    },
    [plansByUri],
  );
  const planStatusForPath = useCallback(
    (path: string) => plansByUri[path]?.status || ("open" as const),
    [plansByUri],
  );
  const onBuildPlanPath = useCallback(
    (path: string, sessionId?: string) => {
      const key = path.trim();
      if (!key) return;
      const record = plansByUri[key];
      if (record?.status === "building" || record?.status === "built") return;
      const chat =
        (sessionId && chats.find((item) => item.sessionId === sessionId)) ||
        chats.find((item) => item.id === activeChatId);
      if (!chat) {
        notify(new Error("No chat found for this plan’s session"));
        return;
      }
      const name = record?.name || "Plan";
      const prompt = `Build the plan at ${key}`;
      setChatOpen(true);
      if (chat.id !== activeChatId) setActiveChatId(chat.id);

      const previousCapabilities = capabilities;
      const previousPendingMode = pendingModeIdRef.current;
      applyOptimisticConfig("__mode", "agent");
      pendingModeIdRef.current = "agent";

      void (async () => {
        try {
          const state = await api.setMode(chat.id, "agent");
          // Chat-switch load may clear pending; re-assert so seed keeps agent.
          pendingModeIdRef.current = "agent";
          applySessionCapabilities(state);
          setPlansByUri((store) =>
            upsertPlanRecord(store, key, { status: "building", planUri: key, name }),
          );
          buildingPlanKeyRef.current = key;
          void sendToChat(chat.id, prompt);
        } catch (error) {
          pendingModeIdRef.current = previousPendingMode;
          setCapabilities(previousCapabilities);
          notify(error);
        }
      })();
    },
    [
      activeChatId,
      applySessionCapabilities,
      capabilities,
      chats,
      notify,
      plansByUri,
      sendToChat,
    ],
  );
  const onBuildPlan = useCallback(
    (event: StreamEvent) => {
      const path =
        (typeof event.planUri === "string" && event.planUri.trim()) ||
        (typeof event.path === "string" && event.path.trim()) ||
        "";
      if (!path) return;
      onBuildPlanPath(path, typeof event.sessionId === "string" ? event.sessionId : undefined);
    },
    [onBuildPlanPath],
  );

  // Deep-link ?hitl= / bootstrap focus: select the matching chat when known.
  useEffect(() => {
    if (!focusedHitlId || !chats.length) return;
    const item = hitl.find(
      (entry) => entry.breakpointId === focusedHitlId || entry.id === focusedHitlId,
    );
    if (!item) return;
    const chatId = chatIdForHitl(item, chats);
    if (chatId && chatId !== activeChatId) {
      setActiveChatId(chatId);
      setChatOpen(true);
    }
  }, [focusedHitlId, hitl, chats, activeChatId]);

  const resolveHitl = async (resolution: unknown) => {
    const item = activeHitl;
    if (!item) return;
    try {
      await api.resolveHitl(item.breakpointId, resolution);
      setHitl((value) => value.filter((entry) => entry.breakpointId !== item.breakpointId));
    } catch (error) {
      notify(error);
    }
  };
  const topbarLabel = chatOpen
    ? (activeChat?.title || "Untitled")
    : (instanceNickname || "Cursor");
  const openFileFromChat = useCallback(
    (path: string) => {
      setChatOpen(false);
      void openFile(path);
    },
    [openFile],
  );

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      // Never hijack navigation inside an open Joy listbox/menu.
      if (isInsideOpenMenu(event.target)) return;
      if (event.key === "Escape" && narrowRef.current && (leftOpenRef.current || rightOpenRef.current)) {
        event.preventDefault();
        setLeftOpen(false);
        setRightOpen(false);
        return;
      }
      // Modifier-chord app shortcuts must work everywhere, including while the
      // chat composer is focused; they all require the primary modifier, so
      // they can't interfere with typing.
      if (isToggleChatShortcut(event)) {
        event.preventDefault();
        setChatOpen((value) => !value);
        return;
      }
      if (isToggleExplorerShortcut(event)) {
        event.preventDefault();
        toggleRight();
        return;
      }
      if (isToggleChatManagerShortcut(event)) {
        event.preventDefault();
        toggleLeft();
        chatNavRef.current?.focusList();
        return;
      }
      if (isNewChatShortcut(event)) {
        event.preventDefault();
        startDraft();
        return;
      }
      if (isFocusFileSearchShortcut(event)) {
        event.preventDefault();
        openRight();
        requestAnimationFrame(() => {
          fileSearchRef.current?.focus();
          fileSearchRef.current?.select();
        });
        return;
      }
      if (isSaveFileShortcut(event)) {
        event.preventDefault();
        void saveFile();
        return;
      }
      // Bare-key sidebar navigation must not fire while typing in an input.
      if (isEditableTarget(event.target)) return;
      if (leftOpenRef.current) {
        if (event.key === "ArrowDown") {
          event.preventDefault();
          chatNavRef.current?.move("down");
          return;
        }
        if (event.key === "ArrowUp") {
          event.preventDefault();
          chatNavRef.current?.move("up");
          return;
        }
        if (event.key === "Enter") {
          event.preventDefault();
          chatNavRef.current?.activate();
          return;
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [openRight, saveFile, startDraft, toggleLeft, toggleRight]);

  const runInstall = useCallback(async () => {
    setSetupBusy(true);
    setSetupError(null);
    try {
      setCursorSetup(await api.installCursorAgent());
    } catch (error) {
      setSetupError(error instanceof Error ? error.message : String(error));
    } finally {
      setSetupBusy(false);
    }
  }, []);

  const runLoginStart = useCallback(async () => {
    setSetupBusy(true);
    setSetupError(null);
    try {
      setCursorSetup(await api.startCursorLogin());
    } catch (error) {
      setSetupError(error instanceof Error ? error.message : String(error));
    } finally {
      setSetupBusy(false);
    }
  }, []);

  const runSaveApiKey = useCallback(async (apiKey: string) => {
    setSetupBusy(true);
    setSetupError(null);
    try {
      setCursorSetup(await api.saveCursorApiKey(apiKey));
    } catch (error) {
      setSetupError(error instanceof Error ? error.message : String(error));
    } finally {
      setSetupBusy(false);
    }
  }, []);

  if (!setupLoaded || !setupReady) {
    return (
      <CursorSetupView
        setup={cursorSetup}
        busy={setupBusy || !setupLoaded}
        error={setupError}
        onInstall={() => void runInstall()}
        onLoginStart={() => void runLoginStart()}
        onSubmitApiKey={(key) => void runSaveApiKey(key)}
      />
    );
  }

  return (
    <Box
      sx={{
        display: "flex",
        width: "100%",
        height: "100vh",
        "@supports (height: 100dvh)": { height: "100dvh" },
        overflow: "hidden",
        bgcolor: "#0b0c0f",
        color: "#e7e8ec",
      }}
    >
      {leftOpen && narrow && <SidebarScrim onClose={() => setLeftOpen(false)} />}
      {leftOpen && (
        <ChatSidebar
          ref={chatNavRef}
          chats={chats}
          active={activeChatId}
          loading={chatLoading}
          open={leftOpen}
          layout={sidebarLayout}
          hitlChatIds={hitlChatIds}
          select={selectChat}
          create={startDraft}
          rename={(chat) => void renameChat(chat)}
          remove={(chat) => void deleteChat(chat)}
        />
      )}
      <Box sx={{ flex: 1, minWidth: 0, height: "100%", display: "flex", flexDirection: "column", bgcolor: "#0c0d10" }}>
        <Box
          className="topbar"
          sx={{
            flex: "0 0 39px",
            px: "7px",
            borderBottom: "1px solid #23252c",
            bgcolor: "#101116",
            position: "relative",
            // Above drawer scrim so menu/explorer toggles stay tappable on mobile.
            zIndex: narrow && (leftOpen || rightOpen) ? DRAWER_Z + 1 : 4,
          }}
        >
          <Tooltip title={leftOpen ? "Hide chats (Ctrl+Shift+L)" : "Show chats (Ctrl+Shift+L)"}>
            <IconButton size="sm" onClick={toggleLeft}>{leftOpen ? <PanelLeftClose size={16} /> : <MenuIcon size={16} />}</IconButton>
          </Tooltip>
          <Typography level="body-xs" noWrap>{topbarLabel}</Typography>
          <Box className="topbar-actions">
            <Tooltip title={rightOpen ? "Hide explorer (Ctrl+Shift+E)" : "Show explorer (Ctrl+Shift+E)"}>
              <IconButton size="sm" onClick={toggleRight}>
                {rightOpen ? <PanelRightClose size={16} /> : <Files size={16} />}
              </IconButton>
            </Tooltip>
            <Tooltip title={chatOpen ? "Hide chat (Ctrl+L)" : "Show chat (Ctrl+L)"}>
              <IconButton
                size="sm"
                variant={chatOpen ? "soft" : "plain"}
                color={chatOpen ? "primary" : "neutral"}
                aria-label={chatOpen ? "Hide chat" : "Show chat"}
                aria-pressed={chatOpen}
                onClick={() => setChatOpen((value) => !value)}
              >
                <MessageSquare size={16} />
              </IconButton>
            </Tooltip>
          </Box>
        </Box>
        <Box sx={{ flex: 1, minHeight: 0, position: "relative", display: "flex", overflow: "hidden" }}>
          <Editor
            tabs={tabs}
            activeKey={activeTab}
            labels={labels}
            select={setActiveTab}
            close={closeTab}
            update={updateDraft}
            save={() => void saveFile()}
            addPreview={(path) => void openFile(path, "preview")}
            instanceNickname={instanceNickname}
            planStatusForPath={planStatusForPath}
            onBuildPlanPath={onBuildPlanPath}
            openFile={(path) => void openFile(path)}
          />
          <AnimatePresence>
            {chatOpen && (
              <ChatOverlay
                chat={activeChat}
                composerKey={composerKeyFor({ chatId: activeChatId, draftSessionId })}
                events={activeChatId ? events[activeChatId] || [] : []}
                streamReady={streamReadyChatId === activeChatId}
                running={runningChatId === activeChatId}
                creatingChat={creatingChat}
                capabilities={capabilities}
                hitl={activeHitl}
                acpStatus={acpStatus}
                openFile={openFileFromChat}
                send={send}
                cancel={() => void cancel()}
                config={(id, value) => void setConfig(id, value)}
                resolveHitl={(resolution) => void resolveHitl(resolution)}
                searchFiles={searchMention}
                planStatusFor={planStatusFor}
                planTodosFor={planTodosFor}
                onBuildPlan={onBuildPlan}
              />
            )}
          </AnimatePresence>
        </Box>
      </Box>
      {rightOpen && narrow && <SidebarScrim onClose={() => setRightOpen(false)} />}
      {rightOpen && (
        <FileSidebar
          entries={entries}
          loading={filesLoading}
          directory={directory}
          search={searchSidebar}
          query={fileQuery}
          open={rightOpen}
          layout={sidebarLayout}
          searchRef={fileSearchRef}
          openFile={openFileFromExplorer}
          browse={(path) => void browse(path)}
          createFile={() => {
            if (!fileQuery) setExplorerDialog({ kind: "create" });
          }}
          renameFile={(entry) => setExplorerDialog({ kind: "rename", entry })}
          deleteFile={(entry) => setExplorerDialog({ kind: "delete", entry })}
        />
      )}
      <NameDialog
        open={explorerDialog?.kind === "create"}
        title="New file"
        label="File name"
        confirmLabel="Create"
        busy={explorerBusy}
        onClose={() => {
          if (!explorerBusy) setExplorerDialog(null);
        }}
        onSubmit={(value) => void submitCreateExplorerFile(value)}
      />
      <NameDialog
        open={explorerDialog?.kind === "rename"}
        title="Rename file"
        label="File name"
        confirmLabel="Rename"
        initialValue={
          explorerDialog?.kind === "rename"
            ? (explorerDialog.entry.name || explorerDialog.entry.path.split(/[\\/]/).pop() || "")
            : ""
        }
        busy={explorerBusy}
        onClose={() => {
          if (!explorerBusy) setExplorerDialog(null);
        }}
        onSubmit={(value) => void submitRenameExplorerFile(value)}
      />
      <ConfirmDialog
        open={explorerDialog?.kind === "delete"}
        title="Delete file"
        message={
          explorerDialog?.kind === "delete"
            ? `Delete "${explorerDialog.entry.name || explorerDialog.entry.path.split(/[\\/]/).pop() || explorerDialog.entry.path}"? This cannot be undone.`
            : ""
        }
        confirmLabel="Delete"
        danger
        busy={explorerBusy}
        onClose={() => {
          if (!explorerBusy) setExplorerDialog(null);
        }}
        onConfirm={() => void submitDeleteExplorerFile()}
      />
      <Toasts items={toasts} dismiss={dismissToast} />
    </Box>
  );
}
