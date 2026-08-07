"""Resolve create_plan path hints to WORKSPACE/.cursor/plans files.

Pantheon never writes plan files. Cursor supplies a name/path (absolute,
`.cursor/plans/…`, or bare `*.plan.md`); we coerce under the workspace plans
dir and emit plan_link. When no hint is given, we look for a recently written
plan on disk — no hidden agent follow-up prompt.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from .plan_file import PlanFileError, resolve_plans_path
from .plan_uri import extract_plan_uri, normalize_plan_uri

_CURSOR_PLANS_REL = re.compile(
    r"(?:^|[\s\"'`])(?:\./)?\.cursor/plans/(?P<name>.+?\.plan\.md)\b",
    re.IGNORECASE,
)
_BARE_PLAN_LINE = re.compile(
    r"^\s*[\"'`]?(?P<name>[^/\\\"'<>\n]+?\.plan\.md)[\"'`]?\s*$",
    re.IGNORECASE | re.MULTILINE,
)

_PATH_KEYS = ("planUri", "uri", "filePath", "file_path", "path", "planPath", "plan_path")

# Newest on-disk plan is only considered if written within this window.
RECENT_PLAN_MAX_AGE_SECONDS = 60.0


def parse_plan_path_candidate(text: str) -> str | None:
    """Extract a plan path/filename from text (spaces allowed)."""
    if not isinstance(text, str) or not text.strip():
        return None
    # Prefer relative `.cursor/plans/…` before absolute extract (avoids `/plans/` false positives).
    match = _CURSOR_PLANS_REL.search(text)
    if match:
        return f".cursor/plans/{match.group('name').strip()}"
    found = extract_plan_uri(text)
    if found:
        return found
    bare = _BARE_PLAN_LINE.search(text.strip())
    if bare:
        return bare.group("name").strip()
    for line in text.splitlines():
        line = line.strip().strip("`'\"")
        if line.lower().endswith(".plan.md") and ".plan.md" in line.lower():
            if "/" in line.replace("\\", "/") or "\\" in line:
                lowered = line.replace("\\", "/")
                idx = lowered.lower().find(".cursor/plans/")
                if idx >= 0:
                    return lowered[idx:]
                if lowered.lower().endswith(".plan.md"):
                    return lowered
            else:
                return line
    return None


def coerce_plan_uri(raw: str, *, plans_dir: Path) -> str | None:
    """Map absolute/relative/basename to an absolute path under plans_dir.

    The file need not exist yet — a name is enough to know where it will live.
    """
    text = normalize_plan_uri(raw.strip())
    if not text:
        return None
    lowered = text.replace("\\", "/")
    marker = ".cursor/plans/"
    idx = lowered.lower().find(marker)
    if idx >= 0:
        text = lowered[idx + len(marker) :]
    elif text.startswith("./"):
        text = text[2:]
    try:
        path = resolve_plans_path(text, plans_dir=plans_dir)
    except PlanFileError:
        return None
    return normalize_plan_uri(str(path))


def resolve_existing_plan_uri(raw: str, *, plans_dir: Path) -> str | None:
    """Map agent path/basename to an existing file under plans_dir."""
    coerced = coerce_plan_uri(raw, plans_dir=plans_dir)
    if not coerced:
        return None
    if not Path(coerced).is_file():
        return None
    return coerced


def extract_plan_path_hint(params: dict[str, Any]) -> str | None:
    """Absolute URI, `.cursor/plans/…`, or bare `*.plan.md` from create_plan fields."""
    found = extract_plan_uri(params)
    if found:
        return found
    for key in _PATH_KEYS:
        value = params.get(key)
        if isinstance(value, str) and value.strip():
            candidate = parse_plan_path_candidate(value)
            if candidate:
                return candidate
    return None


def find_recent_plan_uri(
    plans_dir: Path,
    *,
    name_hint: str | None = None,
    max_age_seconds: float = RECENT_PLAN_MAX_AGE_SECONDS,
) -> str | None:
    """Newest `*.plan.md` under plans_dir within max_age; prefer name_hint match."""
    if not plans_dir.is_dir():
        return None
    now = time.time()
    candidates: list[tuple[float, Path]] = []
    for path in plans_dir.iterdir():
        if not path.is_file():
            continue
        name = path.name
        if not name.lower().endswith(".plan.md"):
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        if now - mtime > max_age_seconds:
            continue
        candidates.append((mtime, path))
    if not candidates:
        return None
    if name_hint:
        slug = re.sub(r"[^a-z0-9]+", "", name_hint.lower())
        if slug:
            named = [
                (mtime, path)
                for mtime, path in candidates
                if slug in re.sub(r"[^a-z0-9]+", "", path.stem.lower())
            ]
            if named:
                named.sort(key=lambda item: item[0], reverse=True)
                return normalize_plan_uri(str(named[0][1].resolve()))
    candidates.sort(key=lambda item: item[0], reverse=True)
    return normalize_plan_uri(str(candidates[0][1].resolve()))
