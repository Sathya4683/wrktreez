"""Tests for wrktreez.init — install yaml + hook + settings.json + .gitignore."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from wrktreez.config import ConfigError
from wrktreez.init import _is_git_repo, run


def test_init_fails_outside_git_repo(tmp_path: Path) -> None:
    code = run(path=str(tmp_path), force=False)
    assert code == 1


def test_init_writes_yaml_and_settings(tmp_git_repo: Path) -> None:
    code = run(path=str(tmp_git_repo), force=False)
    assert code == 0
    yaml_path = tmp_git_repo / "wrktreez.yaml"
    assert yaml_path.exists()
    text = yaml_path.read_text()
    assert "copy:" in text
    assert ".env" in text
    settings_path = tmp_git_repo / ".claude" / "settings.json"
    assert settings_path.exists()
    data = json.loads(settings_path.read_text())
    assert "hooks" in data
    # Both hooks are registered.
    assert "WorktreeCreate" in data["hooks"]
    assert "WorktreeRemove" in data["hooks"]
    create_cmd = data["hooks"]["WorktreeCreate"][0]["hooks"][0]["command"]
    remove_cmd = data["hooks"]["WorktreeRemove"][0]["hooks"][0]["command"]
    assert "wrktreez._hook" in create_cmd
    assert "wrktreez._hook" in remove_cmd
    # Same interpreter for both.
    assert create_cmd == remove_cmd


def test_init_registers_both_hooks_idempotently(tmp_git_repo: Path) -> None:
    run(path=str(tmp_git_repo), force=False)
    run(path=str(tmp_git_repo), force=False)
    settings_path = tmp_git_repo / ".claude" / "settings.json"
    data = json.loads(settings_path.read_text())
    assert len(data["hooks"]["WorktreeCreate"]) == 1
    assert len(data["hooks"]["WorktreeRemove"]) == 1


def test_init_preserves_existing_settings_hooks(tmp_git_repo: Path) -> None:
    claude_dir = tmp_git_repo / ".claude"
    claude_dir.mkdir()
    settings = claude_dir / "settings.json"
    settings.write_text(
        json.dumps(
            {
                "hooks": {
                    "PreToolUse": [
                        {"hooks": [{"type": "command", "command": "echo pre-tool"}]},
                    ],
                },
            },
        ),
    )
    code = run(path=str(tmp_git_repo), force=False)
    assert code == 0
    data = json.loads(settings.read_text())
    assert "PreToolUse" in data["hooks"]
    assert "WorktreeCreate" in data["hooks"]
    assert data["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == "echo pre-tool"


def test_init_is_idempotent(tmp_git_repo: Path) -> None:
    run(path=str(tmp_git_repo), force=False)
    settings_path = tmp_git_repo / ".claude" / "settings.json"
    run(path=str(tmp_git_repo), force=False)
    data = json.loads(settings_path.read_text())
    # Should not duplicate the WorktreeCreate hook.
    assert len(data["hooks"]["WorktreeCreate"]) == 1


def test_init_refuses_to_overwrite_yaml_without_force(tmp_git_repo: Path) -> None:
    yaml = tmp_git_repo / "wrktreez.yaml"
    yaml.write_text("copy:\n  - custom\n")
    run(path=str(tmp_git_repo), force=False)
    assert yaml.read_text() == "copy:\n  - custom\n"


def test_init_force_overwrites_yaml(tmp_git_repo: Path) -> None:
    yaml = tmp_git_repo / "wrktreez.yaml"
    yaml.write_text("copy:\n  - custom\n")
    run(path=str(tmp_git_repo), force=True)
    assert ".env" in yaml.read_text()
    assert "custom" not in yaml.read_text()


def test_init_appends_gitignore_idempotently(tmp_git_repo: Path) -> None:
    run(path=str(tmp_git_repo), force=False)
    run(path=str(tmp_git_repo), force=False)
    gitignore = (tmp_git_repo / ".gitignore").read_text()
    # Should appear exactly once.
    assert gitignore.count(".claude/worktrees/") == 1


def test_init_appends_to_existing_gitignore(tmp_git_repo: Path) -> None:
    (tmp_git_repo / ".gitignore").write_text("node_modules/\n")
    run(path=str(tmp_git_repo), force=False)
    text = (tmp_git_repo / ".gitignore").read_text()
    assert "node_modules/" in text
    assert ".claude/worktrees/" in text


def test_init_creates_gitignore_if_missing(tmp_git_repo: Path) -> None:
    assert not (tmp_git_repo / ".gitignore").exists()
    run(path=str(tmp_git_repo), force=False)
    text = (tmp_git_repo / ".gitignore").read_text()
    assert ".claude/worktrees/" in text
    assert "# wrktreez" in text


def test_init_refuses_disable_all_hooks(tmp_git_repo: Path) -> None:
    claude_dir = tmp_git_repo / ".claude"
    claude_dir.mkdir()
    settings = claude_dir / "settings.json"
    settings.write_text(json.dumps({"disableAllHooks": True}))
    with pytest.raises(ConfigError):
        run(path=str(tmp_git_repo), force=False)


def test_init_writes_bash_fallback_executable(tmp_git_repo: Path) -> None:
    run(path=str(tmp_git_repo), force=False)
    script = tmp_git_repo / ".claude" / "hooks" / "worktree-create.sh"
    assert script.exists()
    assert os.access(script, os.X_OK)


def test_is_git_repo_true_for_git_repo(tmp_git_repo: Path) -> None:
    assert _is_git_repo(tmp_git_repo) is True


def test_is_git_repo_false_for_non_git(tmp_path: Path) -> None:
    assert _is_git_repo(tmp_path) is False
