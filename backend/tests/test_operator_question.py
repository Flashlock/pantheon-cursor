from __future__ import annotations

from typing import Any

import pytest

from pantheon_cursor.operator_question import (
    OperatorQuestionError,
    format_ask_question_acp_outcome,
    format_ask_question_mcp_result,
    validate_questions,
)


def test_validate_questions_ok() -> None:
    questions = validate_questions(
        [
            {
                "id": "scope",
                "prompt": "Which scope?",
                "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}],
            }
        ]
    )
    assert questions[0]["id"] == "scope"
    assert len(questions[0]["options"]) == 2


def test_validate_questions_accepts_aliases() -> None:
    questions = validate_questions(
        [
            {
                "questionId": "q1",
                "question": "Pick one",
                "options": [{"optionId": "x", "name": "X"}],
            }
        ]
    )
    assert questions[0]["id"] == "q1"
    assert questions[0]["prompt"] == "Pick one"
    assert questions[0]["options"][0]["id"] == "x"
    assert questions[0]["options"][0]["label"] == "X"


@pytest.mark.parametrize(
    "raw",
    [
        None,
        [],
        [{"prompt": "no id", "options": [{"id": "a", "label": "A"}]}],
        [{"id": "q", "options": [{"id": "a", "label": "A"}]}],
        [{"id": "q", "prompt": "p", "options": []}],
        [{"id": "q", "prompt": "p", "options": [{"id": "a"}]}],
    ],
)
def test_validate_questions_rejects_bad(raw: Any) -> None:
    with pytest.raises(OperatorQuestionError):
        validate_questions(raw)


def test_format_ask_question_acp_outcome() -> None:
    result = format_ask_question_acp_outcome({"answers": {"scope": ["a"]}})
    assert result["outcome"]["outcome"] == "answered"
    assert result["outcome"]["answers"] == [
        {"questionId": "scope", "selectedOptionIds": ["a"]}
    ]


def test_format_ask_question_mcp_result_json() -> None:
    result = format_ask_question_mcp_result({"answers": {"scope": "a"}})
    assert result["content"][0]["type"] == "text"
    assert '"answered"' in result["content"][0]["text"]
    assert "scope" in result["content"][0]["text"]
