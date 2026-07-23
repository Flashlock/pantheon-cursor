# Pantheon Cursor

Pantheon Cursor runs the Cursor agent CLI against one configured workspace and exposes its chat, model, HITL, and workspace-file APIs through Pantheon Hub. The Hub also serves the production MFE from `dist_mfe`; the Vite process is never exposed directly.

## Configuration

`WORKSPACE` is required and must be an existing absolute directory. Pantheon supplies the instance identity, proxy secret, service port, data directory, and Hub connection variables when it starts the agent. `CURSOR_AGENT_CLI` may point to an absolute Cursor agent executable when it cannot be discovered on `PATH`.

## Development

Run `npm run setup` once, then use:

- `npm run build` to build the production MFE, run backend tests, generate `docs/openapi.json` from FastAPI, and freeze the backend into `bin/pantheon-cursor.exe`.
- `npm run build:dev` to build the MFE once, generate `docs/openapi.json` from FastAPI, and freeze the console development launcher into the same binary path.
- `npm run dev` to run the development launcher in the current terminal without freezing it (OpenAPI is rewritten whenever the FastAPI app is created).

The development launcher resolves this package independently of the Hub's sandbox working directory. It runs Uvicorn with reload rooted at `backend/src` and runs `vite build --watch` for the frontend. Both children inherit the launcher's OS standard handles. If either child exits unexpectedly, the launcher logs its exit code and terminates the sibling. Pantheon Hub remains responsible for final Windows process-tree cleanup with `taskkill /T`.

## Package layout

- `backend/` contains the FastAPI service.
- `frontend/` contains the Vite MFE source.
- `dist_mfe/` is generated frontend output served by Pantheon Hub.
- `docs/openapi.json` is generated from FastAPI (`app.openapi()`) on every app create and every build; do not edit it by hand.
- `bin/pantheon-cursor.exe` is the binary referenced by `manifest.json`.
