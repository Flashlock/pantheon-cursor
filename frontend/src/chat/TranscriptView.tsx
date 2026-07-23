import { useCallback, useEffect, useMemo, useState } from "react";

import type { StreamEvent } from "../types";
import ChatTurnView from "./ChatTurnView";
import { groupTranscript } from "./groupTranscript";
import type { ThoughtsMode } from "./ThoughtsAccordion";

export default function TranscriptView({
  events,
  running,
  openFile,
}: {
  events: StreamEvent[];
  running: boolean;
  openFile: (path: string) => void;
}) {
  const turns = useMemo(() => groupTranscript(events), [events]);
  const [expandedTurns, setExpandedTurns] = useState<Set<number>>(() => new Set());

  useEffect(() => {
    if (running) {
      setExpandedTurns((current) => {
        const next = new Set(current);
        next.delete(turns.length - 1);
        return next;
      });
    }
  }, [running, turns.length]);

  const toggleTurn = useCallback((index: number) => {
    setExpandedTurns((current) => {
      const next = new Set(current);
      if (next.has(index)) next.delete(index);
      else next.add(index);
      return next;
    });
  }, []);

  const thoughtsModeForTurn = useCallback(
    (index: number): ThoughtsMode => {
      const isLast = index === turns.length - 1;
      if (isLast && running) return "working";
      if (expandedTurns.has(index)) return "open";
      return "closed";
    },
    [expandedTurns, running, turns.length],
  );

  return (
    <>
      {turns.map((turn, index) => (
        <ChatTurnView
          key={turn.userMessage?.id || `turn-${index}`}
          turn={turn}
          thoughtsMode={thoughtsModeForTurn(index)}
          onToggleThoughts={() => toggleTurn(index)}
          openFile={openFile}
        />
      ))}
    </>
  );
}
