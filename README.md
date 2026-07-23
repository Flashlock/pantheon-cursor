# Pantheon Cursor

Pantheon Cursor runs the Cursor agent CLI against one configured workspace and exposes its chat, model, HITL, and workspace-file APIs through Pantheon Hub. The Hub also serves the production MFE from `dist_mfe`; the Vite process is never exposed directly.

Install into Pantheon Hub from a [GitHub Release](https://github.com/Flashlock/pantheon-cursor/releases) zip asset (`pantheon-cursor-<version>-windows-x86_64.zip`).

## Requirements

- Windows x86_64
- Python 3.11+
- Node.js 20+ (npm)
- Cursor agent CLI available on `PATH`, or set `CURSOR_AGENT_CLI` to its absolute path

## Configuration

`WORKSPACE` is required and must be an existing absolute directory. Pantheon supplies the instance identity, proxy secret, service port, data directory, and Hub connection variables when it starts the agent. `CURSOR_AGENT_CLI` may point to an absolute Cursor agent executable when it cannot be discovered on `PATH`.

## Development

Run `npm run setup` once, then use:

- `npm run build` — production MFE, backend tests, generate OpenAPI from FastAPI, freeze `bin/pantheon-cursor.exe`
- `npm run build:dev` — MFE once, generate OpenAPI from FastAPI, console development launcher at the same binary path
- `npm run dev` — development launcher without freezing (OpenAPI rewritten on app create)
- `npm run test` — backend pytest + frontend vitest

The development launcher resolves this package independently of the Hub's sandbox working directory. It runs Uvicorn with reload rooted at `backend/src` and runs `vite build --watch` for the frontend. Both children inherit the launcher's OS standard handles. If either child exits unexpectedly, the launcher logs its exit code and terminates the sibling. Pantheon Hub remains responsible for final Windows process-tree cleanup with `taskkill /T`.

## Package layout

- `backend/` — FastAPI service
- `frontend/` — Vite MFE source
- `dist_mfe/` — generated frontend output served by Pantheon Hub
- `docs/openapi.json` — generated from FastAPI on every app create and build; do not edit by hand
- `bin/pantheon-cursor.exe` — binary referenced by `manifest.json`
- `manifest.json` — Pantheon agent package manifest (`com.pantheon.cursor`)

## Releases

Push a semver tag to trigger GitHub Actions:

```bash
git tag v0.1.0
git push origin v0.1.0
```

The workflow builds on `windows-latest`, syncs the tag version into package metadata, packages a Hub-installable zip, and attaches it to a GitHub Release for that tag.
