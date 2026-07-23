import { Box, Chip, Typography } from "@mui/joy";
import { ChevronDown, Sparkles, Wrench } from "lucide-react";
import { motion } from "framer-motion";

import Markdown, { linkMentions } from "../Markdown";
import type { StreamEvent } from "../types";
import { thoughtsHeader } from "./groupTranscript";

export type ThoughtsMode = "working" | "closed" | "open";

function ThoughtEntry({
  event,
  openFile,
}: {
  event: StreamEvent;
  openFile: (path: string) => void;
}) {
  const content =
    event.text ??
    (typeof event.content === "string" ? event.content : undefined);

  if (event.type === "thought") {
    return (
      <Box className="thoughts-entry thought">
        <Sparkles size={13} />
        <Typography level="body-xs">{content || "Thinking…"}</Typography>
      </Box>
    );
  }

  const payload = event.input ?? event.output ?? content;
  return (
    <Box className="thoughts-entry tool-card">
      <Wrench size={14} />
      <Box>
        <Typography level="title-sm">
          {event.name || event.title || (event.type === "tool_call" ? "Tool call" : "Tool result")}
        </Typography>
        {payload !== undefined && (
          <pre>
            {typeof payload === "string"
              ? linkMentions(payload, openFile)
              : JSON.stringify(payload, null, 2)}
          </pre>
        )}
      </Box>
      {event.status && <Chip size="sm">{event.status}</Chip>}
    </Box>
  );
}

export default function ThoughtsAccordion({
  events,
  mode,
  onToggle,
  openFile,
}: {
  events: StreamEvent[];
  mode: ThoughtsMode;
  onToggle: () => void;
  openFile: (path: string) => void;
}) {
  if (events.length === 0) return null;

  const title = thoughtsHeader(events);
  const previewEvent = events.find((event) => event.type === "thought") || events[0];
  const previewText =
    previewEvent?.text ??
    (typeof previewEvent?.content === "string" ? previewEvent.content : undefined) ??
    previewEvent?.name ??
    previewEvent?.title ??
    "";

  return (
    <Box className={`thoughts-accordion mode-${mode}`}>
      <button type="button" className="thoughts-accordion-header" onClick={onToggle}>
        <Sparkles size={14} />
        <Typography level="body-sm" className="thoughts-accordion-title">
          {title}
        </Typography>
        {mode === "working" && <span className="thoughts-spinner" />}
        <ChevronDown size={14} className={`thoughts-chevron ${mode === "open" ? "open" : ""}`} />
      </button>
      {mode === "working" && previewText && (
        <Box className="thoughts-preview">
          <Typography level="body-xs">{String(previewText).split(/\r?\n/).slice(0, 3).join("\n")}</Typography>
        </Box>
      )}
      {mode === "open" && (
        <motion.div
          className="thoughts-accordion-body"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
        >
          {events.map((event, index) => (
            <ThoughtEntry key={event.id || `${event.type}-${index}`} event={event} openFile={openFile} />
          ))}
        </motion.div>
      )}
    </Box>
  );
}
