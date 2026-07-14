"""Tests for wrktreez.sync — orchestrator."""

from __future__ import annotations

import subprocess
from pathlib import Path

from wrktreez.sync import run


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def test_sync_copies_listed_files(tmp_path: Path) -> None:
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    (src / ".env").write_text("SECRET=1")
    (src / ".env.example").write_text("EXAMPLE=1")
    (src / "wrktreez.yaml").write_text("copy:\n  - .env\n  - .env.example\n")
    code = run(source=str(src), dest=str(dst), dry_run=False)
    assert code == 0
    assert (dst / ".env").read_text() == "SECRET=1"
    assert (dst / ".env.example").read_text() == "EXAMPLE=1"


def test_sync_overwrites_existing_dest_files(tmp_path: Path) -> None:
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    (src / ".env").write_text("NEW")
    (dst / ".env").write_text("OLD")
    (src / "wrktreez.yaml").write_text("copy:\n  - .env\n")
    code = run(source=str(src), dest=str(dst), dry_run=False)
    assert code == 0
    assert (dst / ".env").read_text() == "NEW"


def test_sync_missing_source_file_warns_not_fails(tmp_path: Path) -> None:
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    (src / "wrktreez.yaml").write_text("copy:\n  - .env\n  - nonexistent.txt\n")
    (src / ".env").write_text("x")
    code = run(source=str(src), dest=str(dst), dry_run=False)
    assert code == 0  # warnings, not failure
    assert (dst / ".env").read_text() == "x"
    assert not (dst / "nonexistent.txt").exists()


def test_sync_missing_config_fails(tmp_path: Path) -> None:
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    code = run(source=str(src), dest=str(dst), dry_run=False)
    assert code == 1


def test_sync_dry_run_does_not_copy(tmp_path: Path, capsys) -> None:
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    (src / ".env").write_text("SECRET")
    (src / "wrktreez.yaml").write_text("copy:\n  - .env\n")
    code = run(source=str(src), dest=str(dst), dry_run=True)
    assert code == 0
    assert not (dst / ".env").exists()
    out = capsys.readouterr()
    assert ".env" in out.err


def test_sync_missing_dest_fails(tmp_path: Path) -> None:
    src = tmp_path / "src"
    dst = tmp_path / "nonexistent"
    src.mkdir()
    (src / "wrktreez.yaml").write_text("copy:\n  - .env\n")
    code = run(source=str(src), dest=str(dst), dry_run=False)
    assert code == 1


def test_sync_missing_source_fails(tmp_path: Path) -> None:
    dst = tmp_path / "dst"
    dst.mkdir()
    code = run(source=str(tmp_path / "missing"), dest=str(dst), dry_run=False)
    assert code == 1


def test_sync_with_glob_pattern(tmp_path: Path) -> None:
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    src.mkdir()
    dst.mkdir()
    (src / "prompts").mkdir()
    (src / "prompts" / "a.md").write_text("a")
    (src / "prompts" / "b.md").write_text("b")
    (src / "prompts" / "nested").mkdir()
    (src / "prompts" / "nested" / "c.md").write_text("c")
    (src / "wrktreez.yaml").write_text("copy:\n  - prompts/**\n")
    code = run(source=str(src), dest=str(dst), dry_run=False)
    assert code == 0
    assert (dst / "prompts" / "a.md").read_text() == "a"
    assert (dst / "prompts" / "b.md").read_text() == "b"
    assert (dst / "prompts" / "nested" / "c.md").read_text() == "c"


def test_sync_copy_all_uses_untracked_files(tmp_git_repo: Path, tmp_path: Path) -> None:
    dst = tmp_path / "dst"
    dst.mkdir()
    (tmp_git_repo / ".env").write_text("SECRET=1")
    (tmp_git_repo / ".gitignore").write_text(".env\n")
    _git(tmp_git_repo, "add", ".gitignore")
    _git(tmp_git_repo, "commit", "-q", "-m", "gitignore")
    (tmp_git_repo / "wrktreez.yaml").write_text("copy: all\n")
    code = run(source=str(tmp_git_repo), dest=str(dst), dry_run=False)
    assert code == 0
    assert (dst / ".env").read_text() == "SECRET=1"


def test_sync_copy_all_skips_node_modules(tmp_git_repo: Path, tmp_path: Path) -> None:
    dst = tmp_path / "dst"
    dst.mkdir()
    (tmp_git_repo / ".gitignore").write_text("node_modules/\n")
    _git(tmp_git_repo, "add", ".gitignore")
    _git(tmp_git_repo, "commit", "-q", "-m", "ignore")
    (tmp_git_repo / "node_modules").mkdir()
    (tmp_git_repo / "node_modules" / "bad.js").write_text("x")
    (tmp_git_repo / "good.md").write_text("x")
    (tmp_git_repo / "wrktreez.yaml").write_text("copy: all\n")
    code = run(source=str(tmp_git_repo), dest=str(dst), dry_run=False)
    assert code == 0
    assert (dst / "good.md").read_text() == "x"
    assert not (dst / "node_modules").exists()


def test_sync_requires_source_arg(tmp_path: Path, capsys) -> None:
    code = run(source=None, dest=str(tmp_path), dry_run=False)
    assert code == 2
    err = capsys.readouterr().err
    assert "--source" in err


def test_sync_requires_dest_arg(tmp_path: Path, capsys) -> None:
    code = run(source=str(tmp_path), dest=None, dry_run=False)
    assert code == 2
    err = capsys.readouterr().err
    assert "--dest" in err
