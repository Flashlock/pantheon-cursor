"""Resolve cursor/create_plan for chat plan_link emission.

Pantheon never writes plan files. create_plan is always accepted. Path hints
(absolute, relative, or bare filename) are coerced under WORKSPACE/.cursor/plans
by the HITL handler before emitting plan_link.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .hitl_payload import plan_document_from_create_plan
from .plan_recover import extract_plan_path_hint


@dataclass(frozen=True)
class CreatePlanView:
    """Normalized create_plan payload for ack + optional plan_link."""

    session_id: str | None
    name: str
    plan: str
    plan_uri: str | None
    overview: str | None
    tool_call_id: str | None
    todos: list[Any]


def resolve_create_plan(params: dict[str, Any]) -> CreatePlanView:
    """Normalize create_plan params. Never raises for missing planUri."""
    session_raw = params.get("sessionId")
    session_id = session_raw.strip() if isinstance(session_raw, str) and session_raw.strip() else None

    name_raw = params.get("name")
    name = name_raw.strip() if isinstance(name_raw, str) and name_raw.strip() else "Plan"

    overview_raw = params.get("overview")
    overview = (
        overview_raw.strip()
        if isinstance(overview_raw, str) and overview_raw.strip()
        else None
    )

    plan_doc = plan_document_from_create_plan(params) or ""
    if not plan_doc.strip():
        parts = [f"# {name}"]
        if overview:
            parts.append(overview)
        plan_doc = "\n\n".join(parts)

    todos_raw = params.get("todos")
    todos = list(todos_raw) if isinstance(todos_raw, list) else []

    tool_call_id = str(params["toolCallId"]) if params.get("toolCallId") is not None else None
    plan_uri = extract_plan_path_hint(params)

    return CreatePlanView(
        session_id=session_id,
        name=name,
        plan=plan_doc.strip(),
        plan_uri=plan_uri,
        overview=overview,
        tool_call_id=tool_call_id,
        todos=todos,
    )


def accepted_create_plan_outcome(view: CreatePlanView) -> dict[str, Any]:
    outcome: dict[str, Any] = {"outcome": "accepted"}
    if view.plan_uri:
        outcome["planUri"] = view.plan_uri
    return {"outcome": outcome}
