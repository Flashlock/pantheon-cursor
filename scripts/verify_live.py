from __future__ import annotations

import argparse
import json
from pathlib import Path

import httpx


def stream_until_stop(
    client: httpx.Client,
    base_url: str,
    chat_id: str,
    stop_on_message: str | None = None,
) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    with client.stream(
        "GET",
        f"{base_url}/api/v1/chats/{chat_id}/events",
        timeout=120,
    ) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data:"):
                continue
            event = json.loads(line[5:].lstrip())
            events.append(event)
            text = str(event.get("text") or event.get("content") or "")
            if stop_on_message and stop_on_message in text:
                return events
            if event.get("type") in {"stop", "error"}:
                return events
    raise RuntimeError("event stream ended before a stop event")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=("create", "load"))
    parser.add_argument("base_url")
    parser.add_argument("proxy_secret")
    parser.add_argument("state_file", type=Path)
    args = parser.parse_args()

    headers = {"X-Pantheon-Proxy-Secret": args.proxy_secret}
    with httpx.Client(headers=headers, timeout=30) as client:
        if args.phase == "create":
            response = client.post(
                f"{args.base_url}/api/v1/chats",
                json={"title": "Live ACP persistence verification"},
            )
            response.raise_for_status()
            chat = response.json()
            chat_id = chat["chatId"]
            prompt = client.post(
                f"{args.base_url}/api/v1/chats/{chat_id}/prompt",
                json={
                    "prompt": (
                        "Reply with exactly: ACP persistence verified. "
                        "Do not use tools."
                    )
                },
            )
            prompt.raise_for_status()
            events = stream_until_stop(client, args.base_url, chat_id)
            args.state_file.parent.mkdir(parents=True, exist_ok=True)
            args.state_file.write_text(json.dumps(chat), encoding="utf-8")
        else:
            chat = json.loads(args.state_file.read_text(encoding="utf-8"))
            chat_id = chat["chatId"]
            loaded = client.post(
                f"{args.base_url}/api/v1/chats/{chat_id}/load",
                json={},
            )
            loaded.raise_for_status()
            events = stream_until_stop(
                client,
                args.base_url,
                chat_id,
                stop_on_message="ACP persistence verified",
            )

    messages = [
        str(event.get("text") or event.get("content") or "")
        for event in events
        if event.get("type") == "message"
    ]
    if not any("ACP persistence verified" in message for message in messages):
        raise RuntimeError(
            f"expected assistant response was not observed: {events!r}"
        )
    print(
        json.dumps(
            {
                "phase": args.phase,
                "chatId": chat_id,
                "sessionId": chat["sessionId"],
                "events": len(events),
            }
        )
    )


if __name__ == "__main__":
    main()
