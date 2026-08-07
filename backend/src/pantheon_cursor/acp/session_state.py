"""Merge rules for live ACP session capability state.

Never blank advertised models/modes with empty patches from sparse RPCs or
notifications. Cursor is the source of truth when it sends real options; silence
or ``[]`` is not a wipe.
"""

from __future__ import annotations

from typing import Any


def _nonempty_list(value: Any) -> list[Any] | None:
    if isinstance(value, list) and value:
        return value
    return None


def _merge_modes(existing: Any, incoming: Any) -> dict[str, Any] | Any:
    base = dict(existing) if isinstance(existing, dict) else {}
    if not isinstance(incoming, dict):
        return base or existing

    available = _nonempty_list(incoming.get("availableModes"))
    if available is not None:
        base["availableModes"] = available
    elif "availableModes" in incoming and "availableModes" not in base:
        # First seed may be empty; allow establishing the key only when absent.
        if isinstance(incoming.get("availableModes"), list):
            base["availableModes"] = incoming["availableModes"]

    if "currentModeId" in incoming and incoming["currentModeId"] is not None:
        base["currentModeId"] = incoming["currentModeId"]

    for key, value in incoming.items():
        if key in {"availableModes", "currentModeId"}:
            continue
        base[key] = value
    return base


def apply_mode_id(state: dict[str, Any], mode_id: str) -> None:
    """Record client/agent mode intent on session state and matching configOptions."""
    modes = state.get("modes") if isinstance(state.get("modes"), dict) else {}
    modes = dict(modes)
    modes["currentModeId"] = mode_id
    state["modes"] = modes
    options = state.get("configOptions")
    if not isinstance(options, list):
        return
    for option in options:
        if not isinstance(option, dict):
            continue
        category = str(option.get("category") or "")
        if option.get("id") == "mode" or category == "mode":
            option["currentValue"] = mode_id


def merge_session_state(state: dict[str, Any], patch: dict[str, Any] | None) -> dict[str, Any]:
    """Shallow-merge ``patch`` into ``state`` with capability-preserving rules."""
    if not patch:
        return state

    for key, value in patch.items():
        if key == "configOptions":
            options = _nonempty_list(value)
            if options is not None:
                state["configOptions"] = options
            elif "configOptions" not in state and isinstance(value, list):
                state["configOptions"] = value
            continue
        if key == "modes":
            state["modes"] = _merge_modes(state.get("modes"), value)
            continue
        if key == "modeId" and value is not None:
            apply_mode_id(state, str(value))
            continue
        state[key] = value
    return state
