import { Box, Button, CircularProgress, Typography } from "@mui/joy";
import { Check, Circle, LoaderCircle, X } from "lucide-react";

import Markdown from "../Markdown";
import type { PlanBuildStatus, PlanTodo } from "./planStatus";

function TodoStatusIcon({ status }: { status?: string }) {
  const normalized = (status || "pending").toLowerCase();
  if (normalized === "completed" || normalized === "complete" || normalized === "done") {
    return <Check size={14} aria-label="completed" />;
  }
  if (normalized === "in_progress" || normalized === "in-progress" || normalized === "active") {
    return <LoaderCircle size={14} aria-label="in progress" />;
  }
  if (normalized === "cancelled" || normalized === "canceled") {
    return <X size={14} aria-label="cancelled" />;
  }
  return <Circle size={14} aria-label="pending" />;
}

export default function PlanEditorView({
  body,
  todos,
  status,
  onBuild,
  openFile,
}: {
  body: string;
  todos: PlanTodo[];
  status: PlanBuildStatus;
  onBuild: () => void;
  openFile: (path: string) => void;
}) {
  const building = status === "building";
  const built = status === "built";

  return (
    <Box sx={{ position: "relative", flex: 1, minHeight: 0, display: "flex", flexDirection: "column" }}>
      <Box
        sx={{
          position: "absolute",
          top: 12,
          right: 16,
          zIndex: 2,
        }}
      >
        <Button
          size="md"
          color="warning"
          variant={built ? "soft" : "solid"}
          disabled={building || built}
          onClick={onBuild}
          startDecorator={building ? <CircularProgress size="sm" color="warning" /> : undefined}
        >
          {built ? "Built" : building ? "Building" : "Build"}
        </Button>
      </Box>
      <Box className="preview-scroll" sx={{ flex: 1, minHeight: 0, px: 2, py: 2, pr: 12 }}>
        {body ? <Markdown openFile={openFile}>{body}</Markdown> : null}
        {todos.length > 0 ? (
          <>
            <Box
              sx={{
                borderTop: "1px solid",
                borderColor: "divider",
                my: 2,
              }}
            />
            <Typography level="title-sm" sx={{ mb: 1 }}>
              Todos
            </Typography>
            <Box
              component="ul"
              sx={{ listStyle: "none", m: 0, p: 0, display: "flex", flexDirection: "column", gap: 0.75 }}
            >
              {todos.map((todo, index) => {
                const done = ["completed", "complete", "done"].includes(
                  (todo.status || "").toLowerCase(),
                );
                const cancelled = ["cancelled", "canceled"].includes(
                  (todo.status || "").toLowerCase(),
                );
                return (
                  <Box
                    component="li"
                    key={todo.id || `${index}:${todo.content}`}
                    sx={{
                      display: "flex",
                      alignItems: "flex-start",
                      gap: 1,
                      color: cancelled ? "neutral.500" : done ? "neutral.400" : "neutral.200",
                      textDecoration: cancelled || done ? "line-through" : "none",
                    }}
                  >
                    <Box sx={{ mt: "2px", color: "warning.300", flexShrink: 0 }}>
                      <TodoStatusIcon status={todo.status} />
                    </Box>
                    <Typography level="body-sm" sx={{ color: "inherit" }}>
                      {todo.content}
                    </Typography>
                  </Box>
                );
              })}
            </Box>
          </>
        ) : null}
      </Box>
    </Box>
  );
}
