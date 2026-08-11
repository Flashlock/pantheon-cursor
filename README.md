# Pantheon Cursor

Pantheon Cursor runs the Cursor agent CLI against one configured workspace and exposes its chat, model, HITL, and workspace-file APIs through Pantheon Hub. The Hub also serves the production MFE from `dist_mfe`; the Vite process is never exposed directly.

Install into Pantheon Hub from a [GitHub Release](https://github.com/Flashlock/pantheon-cursor/releases) zip that matches the Hub OS:

- Windows Hub: `pantheon-cursor-<version>-windows-x86_64.zip` (windows-only manifest, `bin/pantheon-cursor.exe`)
- Linux Hub (Fedora x86_64): `pantheon-cursor-<version>-linux-x86_64.zip` (linux-only manifest, `bin/pantheon-cursor`)

## Requirements

- Windows x86_64 **or** Linux x86_64 (Fedora)
- Python 3.11+
- Node.js 20+ (npm)

The Cursor agent CLI is **bundled** in the release zip as a package seed. Each instance is an isolated sandbox: `WORKSPACE` is the entire Cursor home. Host global CLI / host credentials are never used.

### First-run setup (in the MFE)

A new instance always requires setup before chat. ACP does not start until both steps succeed:

1. **Install into workspace** — copies the package seed to `{WORKSPACE}/bin/cursor-agent`, then smokes the in-sandbox CLI
2. **Sign in with Cursor** — after `cursor-agent login` yields a URL, pantheon-cursor opens it with the **host OS default browser** (outside the instance jail). The setup UI also shows an “Open login page” fallback. This is temporary until Hub can open external URLs for MFEs. Or paste a User API key stored only under `PANTHEON_DATA_DIR`.

Do not install the Cursor agent CLI globally on the host for runtime use.

## Configuration

`WORKSPACE` is required and must be an existing absolute directory. Pantheon supplies the instance identity, proxy secret, service port, data directory, and Hub connection variables when it starts the agent.

On start / install, pantheon-cursor syncs the package seed into:

```text
{WORKSPACE}/bin/cursor-agent/   # only allowed ACP launch target
{WORKSPACE}/.cursor/            # Cursor home (plans, etc.) via HOME jail
```

## Development

Run `npm run setup` once, then use:

- `npm run vendor:cursor-agent` — copy a Cursor agent runtime into `bin/cursor-agent/`
  - Windows: `node.exe` + `index.js` (default `%LOCALAPPDATA%\cursor-agent\versions\*`)
  - Linux: `cursor-agent` binary (default `~/.local/share/cursor-agent/versions\*`)
- `npm run build` — production MFE, backend tests, OpenAPI, freeze Hub binary
- `npm run build:dev` — MFE once, OpenAPI, console development launcher
- `npm run package` — Hub zip for **this OS** (uses `manifest.json` on Windows, `manifest.linux.json` on Linux)
- `npm run dev` — development launcher without freezing
- `npm run test` — backend pytest + frontend vitest

### Fedora local package

```bash
curl https://cursor.com/install -fsS | bash
npm run setup
npm run vendor:cursor-agent
npm run build:dev   # or npm run build
# Hub → Add Agent → this repo root after packaging, or install the linux zip from `npm run package`
```

Linux packages ship a **static** linux-only `manifest.json` inside the zip (from `manifest.linux.json`). Windows packages keep windows-only `manifest.json`.

## Package layout

- `backend/` — FastAPI service
- `frontend/` — Vite MFE source
- `dist_mfe/` — generated frontend output served by Pantheon Hub
- `docs/openapi.json` — generated from FastAPI on every app create and build
- `bin/pantheon-cursor.exe` (Windows) or `bin/pantheon-cursor` (Linux)
- `bin/cursor-agent/` — vendored Cursor agent CLI seed
- `manifest.json` — Windows package manifest
- `manifest.linux.json` — Linux package manifest (copied to `manifest.json` inside the linux zip)

## Releases

```bash
git tag v0.1.0
git push origin v0.1.0
```

CI builds on `windows-latest` and `ubuntu-22.04`, each uploading its OS-specific zip to the GitHub Release.
