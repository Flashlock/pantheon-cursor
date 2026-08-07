from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

from .hitl_resolve import HubInterruptError, raise_hub_interrupt
from .hub import HubClient

EmitHitl = Callable[..., Awaitable[None]]

ASK_QUESTION_METHOD = "cursor/ask_question"
ASK_QUESTION_HEADLINE = "Cursor asks a question"


class OperatorQuestionError(ValueError):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def validate_questions(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, list) or not raw:
        raise OperatorQuestionError("questions must be a non-empty list")
    validated: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise OperatorQuestionError(f"questions[{index}] must be an object")
        question_id = item.get("id") or item.get("questionId")
        if not isinstance(question_id, str) or not question_id.strip():
            raise OperatorQuestionError(f"questions[{index}].id is required")
        prompt = item.get("prompt") or item.get("question")
        if not isinstance(prompt, str) or not prompt.strip():
            raise OperatorQuestionError(f"questions[{index}].prompt is required")
        options_raw = item.get("options")
        if not isinstance(options_raw, list) or not options_raw:
            raise OperatorQuestionError(f"questions[{index}].options must be a non-empty list")
        options: list[dict[str, Any]] = []
        for opt_index, option in enumerate(options_raw):
            if not isinstance(option, dict):
                raise OperatorQuestionError(
                    f"questions[{index}].options[{opt_index}] must be an object"
                )
            option_id = option.get("id") or option.get("optionId")
            if not isinstance(option_id, str) or not option_id.strip():
                raise OperatorQuestionError(
                    f"questions[{index}].options[{opt_index}].id is required"
                )
            label = option.get("label") or option.get("name")
            if not isinstance(label, str) or not label.strip():
                raise OperatorQuestionError(
                    f"questions[{index}].options[{opt_index}].label is required"
                )
            options.append({"id": option_id.strip(), "label": label.strip()})
        question: dict[str, Any] = {
            "id": question_id.strip(),
            "prompt": prompt.strip(),
            "options": options,
        }
        if item.get("allowMultiple") is not None:
            question["allowMultiple"] = bool(item.get("allowMultiple"))
        validated.append(question)
    return validated


def format_ask_question_acp_outcome(resolution: Any) -> dict[str, Any]:
    if isinstance(resolution, dict) and "outcome" in resolution:
        return resolution
    raw_answers = resolution.get("answers", {}) if isinstance(resolution, dict) else {}
    if not isinstance(raw_answers, dict):
        return {"outcome": {"outcome": "cancelled"}}
    answers = []
    for question_id, selected in raw_answers.items():
        selected_ids = selected if isinstance(selected, list) else [selected]
        answers.append(
            {
                "questionId": str(question_id),
                "selectedOptionIds": [str(value) for value in selected_ids if value != ""],
            }
        )
    return {"outcome": {"outcome": "answered", "answers": answers}}


def format_ask_question_mcp_result(resolution: Any) -> dict[str, Any]:
    outcome = format_ask_question_acp_outcome(resolution)
    text = json.dumps(outcome, separators=(",", ":"), ensure_ascii=False)
    return {"content": [{"type": "text", "text": text}]}


async def raise_operator_question(
    *,
    session_id: str | None,
    chat_id: str | None,
    title: str | None,
    questions: list[dict[str, Any]],
    hub: HubClient,
    emit_hitl: EmitHitl | None,
    message: str | None = None,
) -> Any:
    """Raise question HITL on Hub and await Hub resolution only."""
    validated = validate_questions(questions)
    headline = title.strip() if isinstance(title, str) and title.strip() else ASK_QUESTION_HEADLINE
    summary = (
        message.strip()
        if isinstance(message, str) and message.strip()
        else validated[0]["prompt"]
    )
    params: dict[str, Any] = {
        "questions": validated,
        "title": headline,
        "message": summary,
    }
    if session_id:
        params["sessionId"] = session_id
    if chat_id is not None:
        params["chatId"] = chat_id
    payload = {"method": ASK_QUESTION_METHOD, **params}
    try:
        return await raise_hub_interrupt(
            hub,
            method=ASK_QUESTION_METHOD,
            headline=headline,
            summary=summary,
            payload=payload,
            session_id=session_id,
            chat_id=chat_id,
            emit_hitl=emit_hitl,
            emit_params=params,
            source="operator_question",
        )
    except HubInterruptError as exc:
        raise OperatorQuestionError(str(exc)) from exc
