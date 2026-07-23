# Turn-scoped Cursor chat streaming

Idle chats use REST. SSE exists only for an **active prompt turn**.

## Lifecycle

```text
Idle → GET /transcript (+ GET config/load separately)
     → POST /prompt (202) → GET /events
     → HITL wait is non-terminal (same SSE)
     → stop | error → server closes body → idle REST
```

No auto-reconnect. At most one SSE per chat (client aborts/replaces).

## Terminal events

| Terminal | Notes |
|----------|--------|
| `stop` | Includes `reason`: cancelled, timeout, ACP stop reason |
| `error` | Turn failed |

Server closes the HTTP body **immediately after** a terminal frame. `hitl`, `ping`, `message`, tools, etc. are non-terminal.

## `running` startup hint

`GET /transcript` may return `"running": true`. That is a snapshot hint to reattach SSE. After SSE attaches, **stream events** own turn state — clear local running on `stop`/`error`, not by polling `running`.

Valid: `{ "running": true, "events": [] }`.

## Ordering

```text
Transcript (REST) → Replay (SSE) → Live (SSE)
```

Client must not append live frames before `stream_ready`.

## Gap guarantee

`GET .../events` replays retained session events, then `stream_ready`, then live. Client merges with `applyStreamReplay` so events are not duplicated.

## Single active prompt

`POST /prompt` while a prompt is active → **409**. Client reattaches the turn stream; it does not stack prompts.

## Keepalive

Every 15s of silence the server emits `data: {"type":"ping"}`. Implementation must race the next event against a timer **without** cancelling the subscriber await (do not `wait_for` async-generator `__anext__`).
