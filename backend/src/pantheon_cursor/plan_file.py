"""Read-only access + parse helpers for Cursor plan files under WORKSPACE/.cursor/plans."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .cursor_runtime import plans_dir_for_workspace
from .plan_uri import normalize_plan_uri

_SESSION_COMMENT = re.compile(
    r"<!--\s*([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\s*-->"
)
_FRONTMATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)


class PlanFileError(ValueError):
    pass


def default_plans_dir(workspace: Path | None = None) -> Path:
    """Plans live under the instance workspace after HOME jail (WORKSPACE/.cursor/plans)."""
    if workspace is None:
        raise PlanFileError("workspace is required for plans directory")
    return plans_dir_for_workspace(workspace)


def resolve_plans_path(raw: str, *, plans_dir: Path | None = None) -> Path:
    """Return an absolute file path that must live under the Cursor plans directory."""
    root = (plans_dir or default_plans_dir()).expanduser().resolve()
    text = normalize_plan_uri(raw)
    if not text:
        raise PlanFileError("path is required")
    candidate = Path(text).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise PlanFileError("invalid plan path") from exc
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise PlanFileError("path escapes plans directory") from exc
    if resolved.suffix.lower() != ".md" or not resolved.name.lower().endswith(".plan.md"):
        raise PlanFileError("not a plan file")
    return resolved


def read_plan_file(raw: str, *, plans_dir: Path | None = None) -> dict[str, Any]:
    path = resolve_plans_path(raw, plans_dir=plans_dir)
    if not path.is_file():
        raise PlanFileError("plan file not found")
    content = path.read_text(encoding="utf-8")
    parsed = parse_plan_markdown(content)
    return {
        "path": normalize_plan_uri(str(path)),
        "absolutePath": normalize_plan_uri(str(path)),
        "content": content,
        "sessionId": parsed.session_id,
        "name": parsed.name,
        "body": parsed.body,
        "todos": parsed.todos,
    }


@dataclass(frozen=True)
class ParsedPlanFile:
    session_id: str | None
    name: str | None
    body: str
    todos: list[dict[str, Any]]


def parse_plan_markdown(content: str) -> ParsedPlanFile:
    session_id: str | None = None
    match = _SESSION_COMMENT.search(content[:500] if content else "")
    if match:
        session_id = match.group(1)

    rest = content
    # Strip leading HTML comment line(s)
    rest = re.sub(r"\A(?:<!--.*?-->\s*\n)+", "", rest, count=1, flags=re.DOTALL)

    todos: list[dict[str, Any]] = []
    name: str | None = None
    body = rest
    fm = _FRONTMATTER.match(rest)
    if fm:
        front = fm.group(1)
        body = rest[fm.end() :]
        name = _yaml_scalar(front, "name")
        todos = _yaml_todos(front)

    if not name:
        for line in body.splitlines():
            if line.startswith("# "):
                name = line[2:].strip() or None
                break

    return ParsedPlanFile(
        session_id=session_id,
        name=name,
        body=body.strip(),
        todos=todos,
    )


def _yaml_scalar(front: str, key: str) -> str | None:
    pattern = re.compile(rf"(?m)^{re.escape(key)}:\s*(.+?)\s*$")
    hit = pattern.search(front)
    if not hit:
        return None
    value = hit.group(1).strip().strip("\"'")
    return value or None


def _yaml_todos(front: str) -> list[dict[str, Any]]:
    """Minimal todos: parse list items under a top-level `todos:` key."""
    lines = front.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if re.match(r"^todos:\s*$", line))
    except StopIteration:
        return []
    todos: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in lines[start + 1 :]:
        if not line.strip():
            continue
        if re.match(r"^[A-Za-z0-9_]+:", line) and not line.startswith(" "):
            break
        item_match = re.match(r"^\s*-\s+id:\s*(.+)\s*$", line)
        if item_match:
            if current:
                todos.append(current)
            current = {"id": item_match.group(1).strip().strip("\"'")}
            continue
        if current is None:
            # bullet with content only
            bullet = re.match(r"^\s*-\s+(?:content:\s*)?(.+)\s*$", line)
            if bullet and ":" not in bullet.group(1).split()[0]:
                todos.append({"content": bullet.group(1).strip().strip("\"'")})
            continue
        field = re.match(r"^\s+(id|content|status):\s*(.+)\s*$", line)
        if field:
            key, value = field.group(1), field.group(2).strip().strip("\"'")
            current[key] = value
    if current:
        todos.append(current)
    return todos
