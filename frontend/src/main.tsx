import React from "react";
import ReactDOM from "react-dom/client";
import { CssBaseline, CssVarsProvider, extendTheme } from "@mui/joy";
import App from "./App";
import ErrorBoundary from "./ErrorBoundary";
import "./styles.css";

const theme = extendTheme({
  colorSchemes: {
    dark: {
      palette: {
        background: { body: "#0b0c0f", surface: "#111318", popup: "#171920" },
        primary: { solidBg: "#6e63e6", solidHoverBg: "#7f74f2" },
        neutral: { outlinedBorder: "#2b2e36" },
      },
    },
  },
  fontFamily: {
    body: '"Inter", "Segoe UI", system-ui, sans-serif',
    code: '"Cascadia Code", "SFMono-Regular", Consolas, monospace',
  },
  radius: { sm: "6px", md: "9px", lg: "13px" },
  components: {
    JoyTooltip: {
      defaultProps: {
        disableFocusListener: true,
        disableTouchListener: true,
      },
    },
  },
});

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <CssVarsProvider theme={theme} defaultMode="dark">
        <CssBaseline />
        <App />
      </CssVarsProvider>
    </ErrorBoundary>
  </React.StrictMode>,
);
