import type { CursorSetup } from "./types";

export function isCursorSetupReady(setup: CursorSetup | null | undefined): boolean {
  return setup?.runtime === "ready" && setup?.auth === "ready";
}
