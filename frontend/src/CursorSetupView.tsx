import { Box, Button, Input, Sheet, Typography } from "@mui/joy";
import { useState } from "react";
import type { CursorSetup } from "./types";

type Props = {
  setup: CursorSetup | null;
  busy: boolean;
  error: string | null;
  onInstall: () => void;
  onLoginStart: () => void;
  onSubmitApiKey: (apiKey: string) => void;
};

export default function CursorSetupView({
  setup,
  busy,
  error,
  onInstall,
  onLoginStart,
  onSubmitApiKey,
}: Props) {
  const [apiKey, setApiKey] = useState("");
  const runtimeReady = setup?.runtime === "ready";
  const authReady = setup?.auth === "ready";

  return (
    <Box
      sx={{
        width: "100%",
        height: "100vh",
        "@supports (height: 100dvh)": { height: "100dvh" },
        display: "grid",
        placeItems: "center",
        bgcolor: "#0b0c0f",
        color: "#e7e8ec",
        px: 2,
      }}
    >
      <Sheet
        variant="outlined"
        sx={{
          width: "min(440px, 100%)",
          p: 3,
          borderRadius: "12px",
          bgcolor: "#101116",
          borderColor: "#23252c",
          display: "flex",
          flexDirection: "column",
          gap: 2,
        }}
      >
        <Typography level="title-lg">Set up Cursor</Typography>
        <Typography level="body-sm" sx={{ color: "#9aa0ab" }}>
          Pantheon Cursor runs a workspace-local Cursor agent. Install it into this workspace,
          then sign in. Host-global Cursor CLI installs are not used.
        </Typography>

        <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
          <Typography level="title-sm">1. Install agent</Typography>
          <Typography level="body-xs" sx={{ color: "#9aa0ab" }}>
            Runtime: {setup?.runtime ?? "checking…"}
            {setup?.seed === "missing" ? " (package seed missing — reinstall pantheon-cursor)" : ""}
          </Typography>
          <Button
            variant="solid"
            disabled={busy || runtimeReady}
            loading={busy && !runtimeReady}
            onClick={onInstall}
          >
            {runtimeReady ? "Installed" : "Install into workspace"}
          </Button>
        </Box>

        <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
          <Typography level="title-sm">2. Sign in</Typography>
          <Typography level="body-xs" sx={{ color: "#9aa0ab" }}>
            Auth: {setup?.auth ?? "checking…"}
            {setup?.detail ? ` — ${setup.detail}` : ""}
          </Typography>
          <Button
            variant="solid"
            disabled={busy || !runtimeReady || authReady}
            loading={busy && runtimeReady && !authReady}
            onClick={onLoginStart}
          >
            {authReady ? "Signed in" : "Sign in with Cursor"}
          </Button>
          {setup?.loginUrl && !authReady ? (
            <Box sx={{ display: "flex", flexDirection: "column", gap: 0.5 }}>
              <Typography level="body-xs" sx={{ color: "#9aa0ab" }}>
                Your host default browser should open for Cursor login. If it does
                not:
              </Typography>
              <Typography
                component="a"
                level="body-sm"
                href={setup.loginUrl}
                target="_blank"
                rel="noreferrer"
                sx={{ color: "#7aa2ff" }}
              >
                Open login page
              </Typography>
            </Box>
          ) : null}
          <Typography level="body-xs" sx={{ color: "#9aa0ab", mt: 1 }}>
            Or paste a Cursor User API key
          </Typography>
          <Input
            type="password"
            placeholder="Cursor API key"
            value={apiKey}
            disabled={busy || !runtimeReady || authReady}
            onChange={(event) => setApiKey(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && apiKey.trim()) onSubmitApiKey(apiKey.trim());
            }}
          />
          <Button
            variant="outlined"
            disabled={busy || !runtimeReady || authReady || !apiKey.trim()}
            onClick={() => onSubmitApiKey(apiKey.trim())}
          >
            Save API key
          </Button>
        </Box>

        {error ? (
          <Typography level="body-sm" color="danger">
            {error}
          </Typography>
        ) : null}
      </Sheet>
    </Box>
  );
}
