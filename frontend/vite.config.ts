import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig(({ mode }) => ({
  base: "./",
  plugins: [react()],
  build: {
    outDir: "../dist_mfe",
    emptyOutDir: mode !== "development",
    sourcemap: mode === "development",
  },
}));
