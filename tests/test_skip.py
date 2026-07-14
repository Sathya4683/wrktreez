"""Tests for wrktreez.skip — default safety skip-list."""

from __future__ import annotations

import pytest

from wrktreez.skip import DEFAULT_SKIP_DIRS, DEFAULT_SKIP_FILES, matches_skip


@pytest.mark.parametrize(
    "path",
    [
        ".git",
        ".git/HEAD",
        ".git/objects/pack/foo",
        ".claude",
        ".claude/settings.json",
        ".venv",
        ".venv/bin/python",
        "node_modules",
        "node_modules/express/index.js",
        "__pycache__/foo.pyc",
        "dist",
        "dist/index.js",
        "build/output.txt",
        "target/release/binary",
        ".DS_Store",
        ".DS_Store/something",
        ".terraform",
        ".terraform/modules/foo",
    ],
)
def test_skip_matches_known_dirs(path: str) -> None:
    assert matches_skip(path)


@pytest.mark.parametrize(
    "path",
    [
        "wrktreez.yaml",
        ".wrktreez.yaml",
        ".worktreeinclude",
        "Thumbs.db",
        "nested/dir/.DS_Store",
        "docs/wrktreez.yaml",
    ],
)
def test_skip_matches_known_files(path: str) -> None:
    assert matches_skip(path)


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".env.example",
        ".envrc",
        ".envvars",
        ".gitignore",
        "prompts/file.md",
        "src/main.py",
        "API_new.md",
        "ALPG_fruits.json",
        "docs/readme.md",
    ],
)
def test_skip_does_not_match_user_files(path: str) -> None:
    # User files like `.env`, `.envrc`, `.envvars` must not match the skip list —
    # the skip list targets DIRECTORIES (only when they're not the final path component).
    assert not matches_skip(path)


def test_empty_path_is_skipped() -> None:
    assert matches_skip("")


def test_skip_dirs_set_is_non_empty() -> None:
    assert ".git" in DEFAULT_SKIP_DIRS
    assert ".venv" in DEFAULT_SKIP_DIRS
    assert "node_modules" in DEFAULT_SKIP_DIRS


def test_skip_files_set_contains_our_own_config() -> None:
    # If this fails, we will accidentally clone wrktreez.yaml into worktrees,
    # which makes re-running sync from inside a worktree confusing.
    assert "wrktreez.yaml" in DEFAULT_SKIP_FILES
    assert ".wrktreez.yaml" in DEFAULT_SKIP_FILES
    assert ".worktreeinclude" in DEFAULT_SKIP_FILES
