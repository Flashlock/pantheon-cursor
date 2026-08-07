from __future__ import annotations

import asyncio
import fnmatch
import os
import subprocess
import sys
from pathlib import Path

from . import MAX_FILE_BYTES, MAX_SEARCH_RESULTS

# Only the VCS metadata directory is ever excluded outright; it is not project
# content and is pathologically large. Everything else stays referenceable and
# is merely deprioritized in ordering.
_ALWAYS_SKIP_DIRS = {".git"}


def _dot_rank(relative: str) -> int:
    """0 for ordinary paths, 1 for anything under a dot file/dir (deprioritized)."""
    return 1 if any(segment.startswith(".") for segment in relative.split("/")) else 0


class WorkspaceError(ValueError):
    pass


class Workspace:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def resolve(self, relative: str, *, for_write: bool = False) -> Path:
        candidate = self.root / relative.replace("\\", "/")
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise WorkspaceError("invalid workspace path") from exc
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise WorkspaceError("path escapes workspace") from exc
        current = self.root
        for part in Path(relative.replace("\\", "/")).parts:
            if part in {"", ".", ".."}:
                continue
            current /= part
            if current.is_symlink():
                raise WorkspaceError("symbolic links are not supported")
        if for_write:
            try:
                parent = resolved.parent.resolve(strict=True)
            except OSError as exc:
                raise WorkspaceError("parent directory does not exist") from exc
            try:
                parent.relative_to(self.root)
            except ValueError as exc:
                raise WorkspaceError("path escapes workspace") from exc
        return resolved

    @staticmethod
    def _decode(data: bytes) -> str:
        if b"\0" in data:
            raise WorkspaceError("binary files are not supported")
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError("binary files are not supported") from exc

    async def read(self, relative: str) -> str:
        def operation() -> str:
            path = self.resolve(relative)
            if not path.is_file():
                raise WorkspaceError("file not found")
            if path.stat().st_size > MAX_FILE_BYTES:
                raise WorkspaceError("file exceeds size limit")
            return self._decode(path.read_bytes())

        return await asyncio.to_thread(operation)

    async def write(self, relative: str, content: str) -> None:
        encoded = content.encode("utf-8")
        if len(encoded) > MAX_FILE_BYTES:
            raise WorkspaceError("file exceeds size limit")

        def operation() -> None:
            path = self.resolve(relative, for_write=True)
            if path.exists() and path.is_symlink():
                raise WorkspaceError("symbolic links cannot be written")
            temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
            try:
                temporary.write_bytes(encoded)
                os.replace(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)

        await asyncio.to_thread(operation)

    async def delete(self, relative: str) -> None:
        def operation() -> None:
            path = self.resolve(relative)
            if path.is_symlink():
                raise WorkspaceError("symbolic links cannot be deleted")
            if not path.is_file():
                if path.is_dir():
                    raise WorkspaceError("directories cannot be deleted")
                raise WorkspaceError("file not found")
            path.unlink()

        await asyncio.to_thread(operation)

    async def rename(self, from_relative: str, to_relative: str) -> None:
        def operation() -> None:
            source = self.resolve(from_relative)
            if source.is_symlink():
                raise WorkspaceError("symbolic links cannot be renamed")
            if not source.is_file():
                if source.is_dir():
                    raise WorkspaceError("directories cannot be renamed")
                raise WorkspaceError("file not found")
            dest = self.resolve(to_relative, for_write=True)
            if dest.exists():
                raise WorkspaceError("destination already exists")
            source.rename(dest)

        await asyncio.to_thread(operation)

    def _git_files(self) -> list[str] | None:
        """Relative file paths honoring .gitignore, or None if not a usable git repo.

        Uses `git ls-files` so tracked and untracked-but-not-ignored files are
        returned while everything in .gitignore / .git/info/exclude / global
        excludes (node_modules, target, dist, ...) is skipped without a
        hard-coded list. The .git directory is inherently excluded.
        """
        try:
            run_kwargs: dict[str, int] = {}
            if sys.platform == "win32":
                run_kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            proc = subprocess.run(
                ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                cwd=self.root,
                capture_output=True,
                timeout=30,
                check=False,
                **run_kwargs,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if proc.returncode != 0:
            return None
        raw = proc.stdout.decode("utf-8", "surrogateescape")
        return [part for part in raw.split("\0") if part]

    def _candidate_files(self) -> list[str]:
        """All referenceable files as relative posix paths.

        Prefers the project's own .gitignore rules; falls back to a full walk
        that only ever skips the .git metadata directory.
        """
        git_files = self._git_files()
        if git_files is not None:
            return git_files
        result: list[str] = []
        for directory, names, files in os.walk(self.root, followlinks=False):
            names[:] = [
                name
                for name in names
                if name not in _ALWAYS_SKIP_DIRS and not (Path(directory) / name).is_symlink()
            ]
            for name in files:
                path = Path(directory) / name
                if path.is_symlink():
                    continue
                result.append(path.relative_to(self.root).as_posix())
        return result

    async def list(self, pattern: str = "*") -> list[str]:
        def operation() -> list[str]:
            matched = [rel for rel in self._candidate_files() if fnmatch.fnmatch(rel, pattern)]
            # Deprioritize (never hide) dot files/dirs, then alphabetical; cap
            # after sorting so ordinary source fills the budget before dotfiles.
            matched.sort(key=lambda rel: (_dot_rank(rel), rel.lower()))
            return matched[:MAX_SEARCH_RESULTS]

        return await asyncio.to_thread(operation)

    async def paths_matching(self, query: str) -> list[str]:
        """Return every candidate path whose relative path contains query (uncapped)."""
        needle = (query or "").casefold().strip()
        if not needle:
            return []

        def operation() -> list[str]:
            matched = [
                rel for rel in self._candidate_files() if needle in rel.casefold()
            ]
            matched.sort(key=lambda rel: (_dot_rank(rel), rel.lower()))
            return matched

        return await asyncio.to_thread(operation)

    async def entries(self, relative: str = "") -> list[dict[str, object]]:
        def operation() -> list[dict[str, object]]:
            directory = self.resolve(relative)
            if not directory.is_dir():
                raise WorkspaceError("directory not found")
            result: list[dict[str, object]] = []
            for path in directory.iterdir():
                if path.is_symlink():
                    continue
                item_relative = path.relative_to(self.root).as_posix()
                is_directory = path.is_dir()
                result.append(
                    {
                        "path": item_relative,
                        "name": path.name,
                        "type": "directory" if is_directory else "file",
                        "isDirectory": is_directory,
                        "size": None if is_directory else path.stat().st_size,
                    }
                )
            return sorted(
                result,
                key=lambda item: (
                    not bool(item["isDirectory"]),
                    str(item["name"]).startswith("."),
                    str(item["name"]).lower(),
                ),
            )

        return await asyncio.to_thread(operation)

    async def search(self, query: str, pattern: str = "*") -> list[dict[str, object]]:
        if not query:
            raise WorkspaceError("query is required")

        def operation() -> list[dict[str, object]]:
            matches: list[dict[str, object]] = []
            candidates = [rel for rel in self._candidate_files() if fnmatch.fnmatch(rel, pattern)]
            candidates.sort(key=lambda rel: (_dot_rank(rel), rel.lower()))
            for relative in candidates:
                path = self.root / relative
                try:
                    if path.is_symlink() or path.stat().st_size > MAX_FILE_BYTES:
                        continue
                    text = self._decode(path.read_bytes())
                except (OSError, WorkspaceError):
                    continue
                for number, line in enumerate(text.splitlines(), 1):
                    if query.casefold() in line.casefold():
                        matches.append({"path": relative, "line": number, "text": line})
                        if len(matches) >= MAX_SEARCH_RESULTS:
                            return matches
            return matches

        return await asyncio.to_thread(operation)
