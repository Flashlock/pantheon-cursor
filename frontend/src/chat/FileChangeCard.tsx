import { Box, Typography } from "@mui/joy";
import { FileCode2 } from "lucide-react";

import { fileLabel } from "../mentions";
import type { StreamEvent } from "../types";
import { fileChangePath, fileChangePreview } from "./groupTranscript";

export default function FileChangeCard({
  event,
  onOpenFile,
}: {
  event: StreamEvent;
  onOpenFile: (path: string) => void;
}) {
  const path = fileChangePath(event);
  const preview = fileChangePreview(event);
  if (!path) return null;
  const label = fileLabel(path);

  return (
    <Box className="file-change-card">
      <button type="button" className="file-change-header" onClick={() => onOpenFile(path)}>
        <FileCode2 size={14} />
        <Typography level="title-sm">{label}</Typography>
      </button>
      {preview && (
        <Box className="file-change-preview">
          <pre>{preview}</pre>
        </Box>
      )}
    </Box>
  );
}
