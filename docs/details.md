# Pantheon Cursor

Pantheon Cursor runs the Cursor agent CLI against one configured workspace and exposes its chat, model, HITL, and workspace-file APIs through Pantheon Hub. The Hub also serves the production MFE from `dist_mfe`; the Vite process is never exposed directly.

## Configuration

`WORKSPACE` is required and must be an existing absolute directory. Pantheon supplies the instance identity, proxy secret, service port, data directory, and Hub connection variables when it starts the agent.

The Cursor agent CLI is materialized under `{WORKSPACE}/bin/cursor-agent` only via explicit setup install (never on boot). Node runs only from that tree; install crypto-smokes it under the jail and fails closed on CSPRNG/crash. Global host installs are never discovered. CLI/ACP children receive an allowlisted env whose profile and Windows layout roots are under `WORKSPACE` (`USERPROFILE`, `APPDATA`, `ProgramFiles`, `ProgramData`, `PUBLIC`, etc.); `PATH` is `System32` plus the sandbox agent dir only — host AppData, host Program Files, host PATH, and credentials are not inherited.

The MFE gates chat behind setup: install, then browser login (CLI opens the system browser) or an instance API key under `PANTHEON_DATA_DIR`. ACP stays `setup_required` until both runtime and auth are ready.

## Development

Run `npm run setup` once, then use:

- `npm run vendor:cursor-agent` to populate `bin/cursor-agent/` from a local Cursor agent runtime.
- `npm run build` to build the production MFE, run backend tests, generate `docs/openapi.json` from FastAPI, and freeze the backend into `bin/pantheon-cursor.exe`.
- `npm run build:dev` to build the MFE once, generate `docs/openapi.json` from FastAPI, and freeze the console development launcher into the same binary path.
- `npm run package` to build the Hub zip (fails if `bin/cursor-agent` is missing).
- `npm run dev` to run the development launcher in the current terminal without freezing it (OpenAPI is rewritten whenever the FastAPI app is created).

The development launcher resolves this package independently of the Hub's sandbox working directory. It runs Uvicorn with reload rooted at `backend/src` and runs `vite build --watch` for the frontend. Both children inherit the launcher's OS standard handles. If either child exits unexpectedly, the launcher logs its exit code and terminates the sibling. Pantheon Hub remains responsible for final Windows process-tree cleanup with `taskkill /T`.

## Package layout

- `backend/` contains the FastAPI service.
- `frontend/` contains the Vite MFE source.
- `dist_mfe/` is generated frontend output served by Pantheon Hub.
- `docs/openapi.json` is generated from FastAPI (`app.openapi()`) on every app create and every build; do not edit it by hand.
- `bin/pantheon-cursor.exe` is the binary referenced by `manifest.json`.
- `bin/cursor-agent/` is the vendored Cursor agent CLI seed shipped in the release zip.
