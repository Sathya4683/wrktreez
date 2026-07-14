"""Tests for wrktreez.listing — git ls-files wrapper."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from wrktreez.listing import ListingError, untracked_files


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def test_untracked_files_returns_only_untracked(tmp_git_repo: Path) -> None:
    # Create a tracked and an untracked file.
    (tmp_git_repo / "tracked.txt").write_text("tracked")
    _git(tmp_git_repo, "add", "tracked.txt")
    _git(tmp_git_repo, "commit", "-q", "-m", "track")
    (tmp_git_repo / "untracked.txt").write_text("untracked")
    result = untracked_files(tmp_git_repo)
    assert "untracked.txt" in result
    assert "tracked.txt" not in result
    assert "README.md" not in result  # tracked


def test_untracked_files_includes_gitignored(tmp_git_repo: Path) -> None:
    # `.env` is gitignored but untracked — should be in result.
    (tmp_git_repo / ".gitignore").write_text(".env\n")
    _git(tmp_git_repo, "add", ".gitignore")
    _git(tmp_git_repo, "commit", "-q", "-m", "gitignore")
    (tmp_git_repo / ".env").write_text("SECRET=x")
    result = untracked_files(tmp_git_repo)
    assert ".env" in result


def test_untracked_files_excludes_safety_skip_list(tmp_git_repo: Path) -> None:
    # Ignore patterns that don't target .gitignore itself.
    (tmp_git_repo / ".gitignore").write_text("node_modules/\n__pycache__/\n")
    _git(tmp_git_repo, "add", ".gitignore")
    _git(tmp_git_repo, "commit", "-q", "-m", "ignore")
    # Create files inside a safety-skip directory and outside.
    (tmp_git_repo / "node_modules").mkdir()
    (tmp_git_repo / "node_modules" / "bad.js").write_text("x")
    (tmp_git_repo / "__pycache__").mkdir()
    (tmp_git_repo / "__pycache__" / "junk.pyc").write_text("x")
    (tmp_git_repo / "good.md").write_text("x")
    result = untracked_files(tmp_git_repo)
    assert "good.md" in result
    # git's --directory collapses directory contents; our safety-list filter then
    # removes them.
    assert "node_modules" not in result
    assert "__pycache__" not in result


def test_untracked_files_excludes_dotgit(tmp_git_repo: Path) -> None:
    # git ls-files must NEVER return .git contents.
    (tmp_git_repo / ".gitignore").write_text("*\n!.gitignore\n")
    _git(tmp_git_repo, "add", "-f", ".gitignore")
    _git(tmp_git_repo, "commit", "-q", "-m", "ignore all")
    result = untracked_files(tmp_git_repo)
    assert not any(p.startswith(".git/") or p == ".git" for p in result)


def test_untracked_files_handles_nested_gitignore(tmp_git_repo: Path) -> None:
    (tmp_git_repo / ".gitignore").write_text("/keep\n")
    (tmp_git_repo / "prompts").mkdir()
    (tmp_git_repo / "prompts" / ".gitignore").write_text("*.secret\n")
    _git(tmp_git_repo, "add", ".gitignore", "prompts/.gitignore")
    _git(tmp_git_repo, "commit", "-q", "-m", "nested gitignore")
    (tmp_git_repo / "keep").write_text("k")
    (tmp_git_repo / "prompts" / "good.md").write_text("g")
    (tmp_git_repo / "prompts" / "bad.secret").write_text("s")
    result = untracked_files(tmp_git_repo)
    # Gitignored files (like .env, which the user typically wants) ARE included.
    assert "keep" in result
    assert "prompts/bad.secret" in result
    # Non-ignored untracked files are also included.
    assert "prompts/good.md" in result


def test_untracked_files_in_empty_repo(tmp_git_repo: Path) -> None:
    result = untracked_files(tmp_git_repo)
    assert "README.md" not in result
    assert result == []


def test_untracked_files_in_non_git_dir(tmp_path: Path) -> None:
    (tmp_path / "f.txt").write_text("x")
    with pytest.raises(ListingError):
        untracked_files(tmp_path)


def test_untracked_files_returns_sorted_unique(tmp_git_repo: Path) -> None:
    (tmp_git_repo / ".gitignore").write_text("*.secret\n")
    _git(tmp_git_repo, "add", ".gitignore")
    _git(tmp_git_repo, "commit", "-q", "-m", "ignore")
    (tmp_git_repo / "a.txt").write_text("a")
    (tmp_git_repo / "b.txt").write_text("b")
    (tmp_git_repo / "c.txt").write_text("c")
    result = untracked_files(tmp_git_repo)
    assert result == sorted(result)
    assert len(result) == len(set(result))
