from __future__ import annotations

import os
import shutil
import subprocess

import pytest

from pantheon_cursor.workspace import Workspace, WorkspaceError


def _git_init(path) -> bool:
    if shutil.which("git") is None:
        return False
    result = subprocess.run(
        ["git", "init"], cwd=path, capture_output=True, check=False
    )
    return result.returncode == 0


@pytest.mark.asyncio
async def test_workspace_read_write_list_search(tmp_path):
    (tmp_path / "src").mkdir()
    workspace = Workspace(tmp_path)
    await workspace.write("src/example.txt", "Hello\nPantheon")
    assert await workspace.read("src/example.txt") == "Hello\nPantheon"
    assert await workspace.list("*.txt") == ["src/example.txt"]
    assert await workspace.search("pantheon") == [
        {"path": "src/example.txt", "line": 2, "text": "Pantheon"}
    ]


@pytest.mark.asyncio
async def test_workspace_rejects_escape_and_binary(tmp_path):
    workspace = Workspace(tmp_path)
    (tmp_path / "binary").write_bytes(b"a\0b")
    with pytest.raises(WorkspaceError, match="escapes"):
        await workspace.read("../outside")
    with pytest.raises(WorkspaceError, match="binary"):
        await workspace.read("binary")


@pytest.mark.asyncio
async def test_list_honors_gitignore_and_excludes_git_dir(tmp_path):
    if not _git_init(tmp_path):
        pytest.skip("git is not available")
    (tmp_path / "src").mkdir()
    (tmp_path / "ignored").mkdir()
    (tmp_path / ".gitignore").write_text("ignored/\n*.log\n")
    (tmp_path / "src" / "main.py").write_text("print('hi')\n")
    (tmp_path / "ignored" / "secret.py").write_text("nope\n")
    (tmp_path / "app.log").write_text("noise\n")
    workspace = Workspace(tmp_path)

    listed = await workspace.list()
    assert "src/main.py" in listed
    # Untracked-but-not-ignored dotfiles are kept (deprioritized, never hidden).
    assert ".gitignore" in listed
    # Gitignored paths and VCS internals are excluded via the project's rules.
    assert "ignored/secret.py" not in listed
    assert "app.log" not in listed
    assert not any(path.startswith(".git/") for path in listed)
    # Dot entries sort after ordinary source.
    assert listed.index("src/main.py") < listed.index(".gitignore")


@pytest.mark.asyncio
async def test_list_fallback_skips_only_git_dir(tmp_path):
    # No git repo -> os.walk fallback; only the .git directory is excluded.
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("[core]\n")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "dep.js").write_text("module.exports = 1\n")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('hi')\n")
    workspace = Workspace(tmp_path)

    listed = await workspace.list()
    assert "src/main.py" in listed
    # Nothing but .git is hidden in the fallback (no arbitrary ignore list).
    assert "node_modules/dep.js" in listed
    assert not any(path.startswith(".git/") for path in listed)


@pytest.mark.asyncio
async def test_entries_deprioritizes_dot_without_hiding(tmp_path):
    (tmp_path / "zeta").mkdir()
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "readme.md").write_text("hi\n")
    workspace = Workspace(tmp_path)

    names = [item["name"] for item in await workspace.entries("")]
    # Directories first (non-dot before dot), then files.
    assert names.index("zeta") < names.index(".hidden")
    assert names.index(".hidden") < names.index("readme.md")
    # Dot dir is present, not hidden.
    assert ".hidden" in names


@pytest.mark.asyncio
async def test_workspace_does_not_follow_symlink(tmp_path):
    if os.name == "nt":
        pytest.skip("Windows symlinks require developer mode")
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("secret")
    (tmp_path / "link").symlink_to(outside)
    workspace = Workspace(tmp_path)
    with pytest.raises(WorkspaceError):
        await workspace.read("link")
    assert "link" not in await workspace.list()
