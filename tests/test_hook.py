"""Tests for wrktreez._hook — WorktreeCreate hook entry point."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from wrktreez import _hook


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def test_creates_worktree_and_syncs(tmp_git_repo: Path, capsys, monkeypatch) -> None:
    # Set up wrktreez config + a real source file
    (tmp_git_repo / ".env").write_text("SECRET=hooktest\n")
    (tmp_git_repo / "wrktreez.yaml").write_text("copy:\n  - .env\n")

    # Patch sys.stdin so the hook receives our payload.
    payload = json.dumps({"name": "feature-x", "cwd": str(tmp_git_repo)})
    monkeypatch.setattr("sys.stdin", _FakeStdin(payload))

    code = _hook.main()
    assert code == 0
    captured = capsys.readouterr()
    # Stdout is the worktree path.
    expected_path = tmp_git_repo / ".claude" / "worktrees" / "feature-x"
    assert captured.out.strip() == str(expected_path)

    # Worktree exists with the file copied.
    assert expected_path.is_dir()
    assert (expected_path / ".env").read_text().rstrip("\n") == "SECRET=hooktest"

    # Branch was created.
    result = subprocess.run(
        ["git", "-C", str(tmp_git_repo), "worktree", "list"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "feature-x" in result.stdout


def test_rejects_missing_name(tmp_git_repo: Path, monkeypatch) -> None:
    payload = json.dumps({"cwd": str(tmp_git_repo)})
    monkeypatch.setattr("sys.stdin", _FakeStdin(payload))
    code = _hook.main()
    assert code == 1


def test_rejects_missing_cwd(tmp_git_repo: Path, monkeypatch) -> None:
    payload = json.dumps({"name": "x"})
    monkeypatch.setattr("sys.stdin", _FakeStdin(payload))
    code = _hook.main()
    assert code == 1


def test_rejects_invalid_json(monkeypatch) -> None:
    monkeypatch.setattr("sys.stdin", _FakeStdin("not json {"))
    code = _hook.main()
    assert code == 1


def test_cleans_up_orphan_on_sync_failure(tmp_git_repo: Path, monkeypatch, capsys) -> None:
    # Source config references a missing file, but sync should warn rather than fail.
    # To trigger a HARD sync failure (which triggers orphan cleanup), we point
    # wrktreez.yaml at a relative path with `..` — but validation rejects that.
    # Instead, let's make the destination's parent non-writable... actually no,
    # we can just monkeypatch sync.run to raise SystemExit(1).
    (tmp_git_repo / ".env").write_text("x")
    (tmp_git_repo / "wrktreez.yaml").write_text("copy:\n  - .env\n")

    payload = json.dumps({"name": "to-clean", "cwd": str(tmp_git_repo)})
    monkeypatch.setattr("sys.stdin", _FakeStdin(payload))

    def fake_sync(source, dest, dry_run):
        # Simulate a hard failure (exit code != 0).
        raise SystemExit(1)

    monkeypatch.setattr("wrktreez._hook.sync_run", fake_sync)

    code = _hook.main()
    assert code == 1

    # The orphan worktree should have been removed.
    expected_path = tmp_git_repo / ".claude" / "worktrees" / "to-clean"
    assert not expected_path.exists()
    result = subprocess.run(
        ["git", "-C", str(tmp_git_repo), "worktree", "list"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "to-clean" not in result.stdout


class _FakeStdin:
    """Minimal in-memory stdin replacement for tests."""

    def __init__(self, data: str) -> None:
        self._data = data

    def read(self) -> str:
        return self._data
