# Pantheon Cursor

Pantheon Cursor runs the Cursor agent CLI against one configured workspace and exposes its chat, model, HITL, and workspace-file APIs through Pantheon Hub. The Hub also serves the production MFE from `dist_mfe`; the Vite process is never exposed directly.

Install into Pantheon Hub from a [GitHub Release](https://github.com/Flashlock/pantheon-cursor/releases) zip asset (`pantheon-cursor-<version>-windows-x86_64.zip`).

## Requirements

- Windows x86_64
- Python 3.11+
- Node.js 20+ (npm)

The Cursor agent CLI is **bundled** in the release zip as a package seed. Each instance is an isolated sandbox: `WORKSPACE` is the entire Cursor home (profile, AppData, temp) and instance Windows layout env (`ProgramFiles`, `ProgramData`, `PUBLIC`). Node runs only from `{WORKSPACE}/bin/cursor-agent`. Host AppData / Program Files / global CLI / host credentials are never used.

### First-run setup (in the MFE)

A new instance always requires setup before chat. ACP does not start until both steps succeed:

1. **Install into workspace** — copies the package seed to `{WORKSPACE}/bin/cursor-agent`, then crypto-smokes in-sandbox Node under the jail (install fails closed on CSPRNG/crash)
2. **Sign in with Cursor** — CLI opens the system browser for login under the instance jail (or paste a User API key stored only under `PANTHEON_DATA_DIR`)

Do not install the Cursor agent CLI globally on the host.

## Configuration

`WORKSPACE` is required and must be an existing absolute directory. Pantheon supplies the instance identity, proxy secret, service port, data directory, and Hub connection variables when it starts the agent.

On start / install, pantheon-cursor syncs the package seed into:

```text
{WORKSPACE}/bin/cursor-agent/   # only allowed ACP launch target
{WORKSPACE}/.cursor/            # Cursor home (plans, etc.) via HOME jail
```

## Development

Run `npm run setup` once, then use:

- `npm run vendor:cursor-agent` — copy a Cursor agent runtime into `bin/cursor-agent/` (`--source` / `CURSOR_AGENT_SOURCE` to a version dir with `node.exe` + `index.js`; defaults to `%LOCALAPPDATA%\cursor-agent\versions\*` only if that host tree still exists)
- `npm run build` — production MFE, backend tests, generate OpenAPI from FastAPI, freeze `bin/pantheon-cursor.exe`
- `npm run build:dev` — MFE once, generate OpenAPI from FastAPI, console development launcher at the same binary path
- `npm run package` — Hub zip (requires vendored `bin/cursor-agent/`)
- `npm run dev` — development launcher without freezing (OpenAPI rewritten on app create)
- `npm run test` — backend pytest + frontend vitest

The development launcher resolves this package independently of the Hub's sandbox working directory. It runs Uvicorn with reload rooted at `backend/src` and runs `vite build --watch` for the frontend. Both children inherit the launcher's OS standard handles. If either child exits unexpectedly, the launcher logs its exit code and terminates the sibling. Pantheon Hub remains responsible for final Windows process-tree cleanup with `taskkill /T`.

## Package layout

- `backend/` — FastAPI service
- `frontend/` — Vite MFE source
- `dist_mfe/` — generated frontend output served by Pantheon Hub
- `docs/openapi.json` — generated from FastAPI on every app create and build; do not edit by hand
- `bin/pantheon-cursor.exe` — binary referenced by `manifest.json`
- `bin/cursor-agent/` — vendored Cursor agent CLI seed (not committed; required for release zip)
- `manifest.json` — Pantheon agent package manifest (`com.pantheon.cursor`)

## Releases

Push a semver tag to trigger GitHub Actions:

```bash
git tag v0.1.0
git push origin v0.1.0
```

The workflow builds on `windows-latest`, installs the Cursor agent CLI as a seed, packages a Hub-installable zip (including `bin/cursor-agent/`), and attaches it to a GitHub Release for that tag.
