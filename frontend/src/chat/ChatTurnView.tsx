import { Box, Typography } from "@mui/joy";
import { motion } from "framer-motion";
import { CircleStop } from "lucide-react";

import Markdown, { linkMentions } from "../Markdown";
import type { StreamEvent } from "../types";
import type { ChatTurn } from "./groupTranscript";
import FileChangeCard from "./FileChangeCard";
import ThoughtsAccordion, { type ThoughtsMode } from "./ThoughtsAccordion";

function InlineEventCard({
  event,
  openFile,
}: {
  event: StreamEvent;
  openFile: (path: string) => void;
}) {
  const content =
    event.text ??
    (typeof event.content === "string" ? event.content : undefined) ??
    (event.plan ? JSON.stringify(event.plan, null, 2) : undefined);

  return (
    <Box className="plan-card">
      <Typography level="title-sm">{event.type === "plan" ? "Plan" : "Tasks"}</Typography>
      <Markdown openFile={openFile}>
        {content || `\`\`\`json\n${JSON.stringify(event.todos || event.content, null, 2)}\n\`\`\``}
      </Markdown>
    </Box>
  );
}

export default function ChatTurnView({
  turn,
  thoughtsMode,
  onToggleThoughts,
  openFile,
}: {
  turn: ChatTurn;
  thoughtsMode: ThoughtsMode;
  onToggleThoughts: () => void;
  openFile: (path: string) => void;
}) {
  const userText = turn.userMessage?.text;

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
      {turn.inline.map((event, index) => (
        <InlineEventCard key={event.id || `inline-${index}`} event={event} openFile={openFile} />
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
        <Box className="stream-error">
          {typeof turn.error.content === "string"
            ? turn.error.content
            : turn.error.reason || "Cursor reported an error"}
        </Box>
      )}
      {turn.stop && (
        <Box className="stop-reason">
          <CircleStop size={13} />
          {turn.stop.reason || turn.stop.status || "Run stopped"}
        </Box>
      )}
    </Box>
  );
}
