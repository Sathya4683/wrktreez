"""Tests for wrktreez.copy — atomic copy, symlink safety, dir tree copy."""

from __future__ import annotations

import os
from pathlib import Path

from wrktreez.copy import (
    _symlink_escapes,
    atomic_copy_file,
    copy_path,
)


def test_copy_path_copies_file(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    dst_root = tmp_path / "dst"
    src_root.mkdir()
    dst_root.mkdir()
    (src_root / ".env").write_text("SECRET=foo\n")
    result = copy_path(src_root, dst_root, ".env")
    assert result.copied is True
    assert (dst_root / ".env").read_text() == "SECRET=foo\n"


def test_copy_path_preserves_metadata(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    dst_root = tmp_path / "dst"
    src_root.mkdir()
    dst_root.mkdir()
    src = src_root / "f.txt"
    src.write_text("data")
    os.chmod(src, 0o600)
    copy_path(src_root, dst_root, "f.txt")
    dst = dst_root / "f.txt"
    assert dst.read_text() == "data"
    assert oct(dst.stat().st_mode & 0o777) == "0o600"


def test_copy_path_overwrites_existing_file(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    dst_root = tmp_path / "dst"
    src_root.mkdir()
    dst_root.mkdir()
    (src_root / ".env").write_text("NEW=1\n")
    (dst_root / ".env").write_text("OLD=2\n")
    copy_path(src_root, dst_root, ".env")
    assert (dst_root / ".env").read_text() == "NEW=1\n"


def test_copy_path_copies_directory_tree(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    dst_root = tmp_path / "dst"
    src_root.mkdir()
    dst_root.mkdir()
    (src_root / "prompts").mkdir()
    (src_root / "prompts" / "a.md").write_text("a")
    (src_root / "prompts" / "b.md").write_text("b")
    (src_root / "prompts" / "nested").mkdir()
    (src_root / "prompts" / "nested" / "c.md").write_text("c")
    result = copy_path(src_root, dst_root, "prompts")
    assert result.copied is True
    assert (dst_root / "prompts" / "a.md").read_text() == "a"
    assert (dst_root / "prompts" / "b.md").read_text() == "b"
    assert (dst_root / "prompts" / "nested" / "c.md").read_text() == "c"


def test_copy_path_dir_copy_skips_safety_list(tmp_path: Path) -> None:
    """When copying a directory, the safety skip-list filters its contents."""
    src_root = tmp_path / "src"
    dst_root = tmp_path / "dst"
    src_root.mkdir()
    dst_root.mkdir()
    prompts = src_root / "prompts"
    prompts.mkdir()
    (prompts / "good.md").write_text("keep")
    (prompts / "node_modules").mkdir()
    (prompts / "node_modules" / "bad.js").write_text("skip")
    (prompts / "__pycache__").mkdir()
    (prompts / "__pycache__" / "junk.pyc").write_text("skip")
    copy_path(src_root, dst_root, "prompts")
    assert (dst_root / "prompts" / "good.md").read_text() == "keep"
    assert not (dst_root / "prompts" / "node_modules").exists()
    assert not (dst_root / "prompts" / "__pycache__").exists()


def test_copy_path_skips_missing_source(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    dst_root = tmp_path / "dst"
    src_root.mkdir()
    dst_root.mkdir()
    result = copy_path(src_root, dst_root, "nope.md")
    assert result.copied is False
    assert result.reason == "missing"


def test_copy_path_skips_symlink_pointing_outside(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    dst_root = tmp_path / "dst"
    src_root.mkdir()
    dst_root.mkdir()
    external = tmp_path / "external_secret"
    external.mkdir()
    (external / "secret.txt").write_text("TOP SECRET")
    # Symlink inside src pointing OUTSIDE src.
    (src_root / "evil_link").symlink_to(external)
    result = copy_path(src_root, dst_root, "evil_link")
    assert result.copied is False
    assert result.reason == "symlink-escape"
    assert not (dst_root / "evil_link").exists()


def test_copy_path_preserves_safe_symlink(tmp_path: Path) -> None:
    """A symlink that stays inside the source root is copied as a symlink."""
    src_root = tmp_path / "src"
    dst_root = tmp_path / "dst"
    src_root.mkdir()
    dst_root.mkdir()
    (src_root / "target.txt").write_text("hi")
    (src_root / "link.txt").symlink_to(src_root / "target.txt")
    result = copy_path(src_root, dst_root, "link.txt")
    assert result.copied is True
    dst_link = dst_root / "link.txt"
    assert dst_link.is_symlink()
    assert dst_link.resolve() == (src_root / "target.txt").resolve()


def test_dry_run_does_not_touch_filesystem(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    dst_root = tmp_path / "dst"
    src_root.mkdir()
    dst_root.mkdir()
    (src_root / ".env").write_text("x")
    result = copy_path(src_root, dst_root, ".env", dry_run=True)
    assert result.copied is True
    assert not (dst_root / ".env").exists()


def test_atomic_copy_replaces_existing(tmp_path: Path) -> None:
    src = tmp_path / "src.txt"
    dst = tmp_path / "dst.txt"
    src.write_text("new")
    dst.write_text("old")
    atomic_copy_file(src, dst)
    assert dst.read_text() == "new"


def test_atomic_copy_creates_parent_dirs(tmp_path: Path) -> None:
    src = tmp_path / "src.txt"
    dst = tmp_path / "nested" / "deep" / "dst.txt"
    src.write_text("hi")
    atomic_copy_file(src, dst)
    assert dst.read_text() == "hi"


def test_symlink_escapes_detects_outside_target(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    src_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = src_root / "l"
    link.symlink_to(outside)
    assert _symlink_escapes(link, src_root) is True


def test_symlink_escapes_allows_internal_target(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    src_root.mkdir()
    (src_root / "real.txt").write_text("hi")
    link = src_root / "l"
    link.symlink_to(src_root / "real.txt")
    assert _symlink_escapes(link, src_root) is False


def test_symlink_escapes_treats_dangling_as_escape(tmp_path: Path) -> None:
    src_root = tmp_path / "src"
    src_root.mkdir()
    link = src_root / "l"
    link.symlink_to(tmp_path / "does_not_exist")
    assert _symlink_escapes(link, src_root) is True
