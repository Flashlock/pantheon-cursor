import { Box, Typography } from "@mui/joy";
import { motion } from "framer-motion";
import { CircleStop, FileText } from "lucide-react";

import Markdown, { linkMentions } from "../Markdown";
import type { StreamEvent } from "../types";
import type { ChatTurn } from "./groupTranscript";
import FileChangeCard from "./FileChangeCard";
import type { PlanBuildStatus } from "./planStatus";
import ThoughtsAccordion, { type ThoughtsMode } from "./ThoughtsAccordion";

function PlanLinkRow({
  event,
  onOpen,
}: {
  event: StreamEvent;
  onOpen: (path: string) => void;
}) {
  const path =
    (typeof event.planUri === "string" && event.planUri.trim()) ||
    (typeof event.path === "string" && event.path.trim()) ||
    "";
  const name = (typeof event.name === "string" && event.name.trim()) || "Plan";
  if (!path) return null;
  return (
    <Box
      className="plan-card plan-link-row"
      onClick={() => onOpen(path)}
      sx={{
        cursor: "pointer",
        display: "flex",
        alignItems: "center",
        gap: 1,
        borderColor: "rgba(231, 178, 74, .45) !important",
        background: "rgba(73, 53, 23, .22) !important",
      }}
    >
      <FileText size={16} />
      <Box sx={{ minWidth: 0, flex: 1 }}>
        <Typography level="title-sm" noWrap>
          {name}
        </Typography>
        <Typography level="body-xs" sx={{ color: "neutral.400" }} noWrap>
          {path}
        </Typography>
      </Box>
    </Box>
  );
}

export default function ChatTurnView({
  turn,
  chatId,
  thoughtsMode,
  onToggleThoughts,
  openFile,
  planStatusFor: _planStatusFor,
  planTodosFor: _planTodosFor,
  onBuildPlan: _onBuildPlan,
}: {
  turn: ChatTurn;
  chatId: string;
  thoughtsMode: ThoughtsMode;
  onToggleThoughts: () => void;
  openFile: (path: string) => void;
  planStatusFor: (event: StreamEvent) => PlanBuildStatus;
  planTodosFor: (event: StreamEvent) => unknown;
  onBuildPlan: (event: StreamEvent) => void;
}) {
  void chatId;
  void _planStatusFor;
  void _planTodosFor;
  void _onBuildPlan;
  const userText = turn.userMessage?.text;
  const inline = turn.inline.filter((event) => event.type === "plan_link");

  return (
    <Box className="chat-turn">
      {userText && (
        <motion.div
          className="message user"
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
        >
          <Typography level="body-sm" sx={{ whiteSpace: "pre-wrap" }}>
            {linkMentions(userText, openFile)}
          </Typography>
        </motion.div>
      )}
      <ThoughtsAccordion
        events={turn.thoughts}
        mode={thoughtsMode}
        onToggle={onToggleThoughts}
        openFile={openFile}
      />
      {turn.fileChanges.map((event, index) => (
        <FileChangeCard
          key={event.id || `file-${index}`}
          event={event}
          onOpenFile={openFile}
        />
      ))}
      {inline.map((event, index) => (
        <PlanLinkRow
          key={event.id || event.planUri || `plan-link-${index}`}
          event={event}
          onOpen={openFile}
        />
      ))}
      {turn.assistantMessage?.text && (
        <motion.div
          className="message assistant"
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
        >
          <Markdown openFile={openFile}>{turn.assistantMessage.text}</Markdown>
        </motion.div>
      )}
      {turn.error && (
        <Typography level="body-sm" color="danger">
          {String(turn.error.content || turn.error.message || "Error")}
        </Typography>
      )}
      {turn.stop && (
        <Typography
          level="body-xs"
          sx={{ color: "neutral.500", display: "flex", alignItems: "center", gap: 0.5 }}
        >
          <CircleStop size={12} />
          {String(turn.stop.reason || "end_turn")}
        </Typography>
      )}
    </Box>
  );
}
