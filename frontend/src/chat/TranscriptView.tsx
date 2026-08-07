import { Box } from "@mui/joy";
import { useCallback, useEffect, useMemo, useState, type Ref } from "react";
import type { VirtuosoHandle } from "react-virtuoso";
import { Virtuoso } from "react-virtuoso";

import type { StreamEvent } from "../types";
import ChatTurnView from "./ChatTurnView";
import { groupTranscript, turnKey } from "./groupTranscript";
import type { PlanBuildStatus, PlanTodo } from "./planStatus";
import type { ThoughtsMode } from "./ThoughtsAccordion";
import { NEAR_BOTTOM_PX } from "./usePinnedScroll";

export default function TranscriptView({
  chatId,
  events,
  running,
  openFile,
  planStatusFor,
  planTodosFor,
  onBuildPlan,
  virtuosoRef,
  followOutput,
  onAtBottomStateChange,
}: {
  chatId: string;
  events: StreamEvent[];
  running: boolean;
  openFile: (path: string) => void;
  planStatusFor: (event: StreamEvent) => PlanBuildStatus;
  planTodosFor: (event: StreamEvent) => PlanTodo[] | undefined;
  onBuildPlan: (event: StreamEvent) => void;
  virtuosoRef: Ref<VirtuosoHandle>;
  followOutput: () => "auto" | false;
  onAtBottomStateChange: (atBottom: boolean) => void;
}) {
  const turns = useMemo(() => groupTranscript(events), [events]);
  const [expandedTurns, setExpandedTurns] = useState<Set<string>>(() => new Set());

  useEffect(() => {
    setExpandedTurns(new Set());
  }, [chatId]);

  useEffect(() => {
    if (!running || turns.length === 0) return;
    const lastKey = turnKey(turns[turns.length - 1], turns.length - 1);
    setExpandedTurns((current) => {
      if (!current.has(lastKey)) return current;
      const next = new Set(current);
      next.delete(lastKey);
      return next;
    });
  }, [running, turns]);

  const toggleTurn = useCallback((key: string) => {
    setExpandedTurns((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }, []);

  const thoughtsModeForTurn = useCallback(
    (index: number, key: string): ThoughtsMode => {
      const isLast = index === turns.length - 1;
      if (isLast && running) return "working";
      if (expandedTurns.has(key)) return "open";
      return "closed";
    },
    [expandedTurns, running, turns.length],
  );

  return (
    <Virtuoso
      key={chatId}
      className="messages"
      style={{
        flex: 1,
        minHeight: 0,
        height: "100%",
        overflowAnchor: "none",
        scrollbarWidth: "thin",
        scrollbarColor: "#4a4e5a transparent",
      }}
      ref={virtuosoRef}
      data={turns}
      computeItemKey={(index, turn) => turnKey(turn, index)}
      defaultItemHeight={120}
      increaseViewportBy={{ top: 600, bottom: 600 }}
      alignToBottom
      atBottomThreshold={NEAR_BOTTOM_PX}
      atBottomStateChange={onAtBottomStateChange}
      followOutput={followOutput}
      initialTopMostItemIndex={
        turns.length > 0 ? { index: turns.length - 1, align: "end" } : 0
      }
      itemContent={(index, turn) => {
        const key = turnKey(turn, index);
        return (
          <Box
            sx={{
              width: "100%",
              maxWidth: "64rem",
              mx: "auto",
              px: "1.5rem",
              pt: index === 0 ? "clamp(1.5rem, 4vw, 3.5rem)" : 0,
              pb: index === turns.length - 1 ? "clamp(1.5rem, 4vw, 3.5rem)" : "10px",
              "@media (max-width: 900px)": { px: "0.75rem" },
            }}
          >
            <ChatTurnView
              turn={turn}
              chatId={chatId}
              thoughtsMode={thoughtsModeForTurn(index, key)}
              onToggleThoughts={() => toggleTurn(key)}
              openFile={openFile}
              planStatusFor={planStatusFor}
              planTodosFor={planTodosFor}
              onBuildPlan={onBuildPlan}
            />
          </Box>
        );
      }}
    />
  );
}
