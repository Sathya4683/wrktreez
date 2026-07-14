"""File/dir copy operations — atomic file copy, dir tree copy, symlink safety check."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from wrktreez.log import warn
from wrktreez.skip import DEFAULT_SKIP_DIRS, DEFAULT_SKIP_FILES, matches_skip


@dataclass(frozen=True)
class CopyResult:
    """Outcome of a single copy operation."""

    src: Path
    dst: Path
    copied: bool
    reason: str = ""  # populated when not copied (e.g. "skipped: symlink outside source")


def copy_path(src_root: Path, dst_root: Path, rel: str, dry_run: bool = False) -> CopyResult:  # noqa: PLR0911
    """Copy the file or directory at `src_root / rel` to `dst_root / rel`.

    `rel` is a relative POSIX path (forward slashes). Caller is responsible for
    validation (e.g. rejecting `..` segments) — this function trusts its inputs.

    Behaviour:
    - Missing source → returns CopyResult(copied=False, reason="missing")
    - Symlink pointing outside src_root.resolve() → returns CopyResult(copied=False, reason="symlink-escape")
    - File → atomic copy via temp file + os.replace()
    - Directory → shutil.copytree with dirs_exist_ok, ignoring the safety skip-list
    - On dry_run, returns CopyResult(copied=True) without touching the filesystem.
    """
    src = src_root / rel
    dst = dst_root / rel

    if not src.exists() and not src.is_symlink():
        return CopyResult(src=src, dst=dst, copied=False, reason="missing")

    if src.is_symlink():
        if _symlink_escapes(src, src_root):
            return CopyResult(
                src=src,
                dst=dst,
                copied=False,
                reason="symlink-escape",
            )
        # Symlink is safe; copy as a symlink (preserves user intent).
        if dry_run:
            return CopyResult(src=src, dst=dst, copied=True)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() or dst.is_symlink():
            dst.unlink()
        os.symlink(os.readlink(src), dst)
        return CopyResult(src=src, dst=dst, copied=True)

    if src.is_dir():
        if dry_run:
            return CopyResult(src=src, dst=dst, copied=True)
        dst.parent.mkdir(parents=True, exist_ok=True)
        if dst.exists() and not dst.is_dir():
            dst.unlink()
        shutil.copytree(
            src,
            dst,
            dirs_exist_ok=True,
            ignore=_safety_ignore,
            symlinks=False,
        )
        return CopyResult(src=src, dst=dst, copied=True)

    if dry_run:
        return CopyResult(src=src, dst=dst, copied=True)
    atomic_copy_file(src, dst)
    return CopyResult(src=src, dst=dst, copied=True)


def atomic_copy_file(src: Path, dst: Path) -> None:
    """Copy a single file atomically via a temp file + os.replace()."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.tmp.{os.getpid()}")
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise


def _symlink_escapes(symlink: Path, root: Path) -> bool:
    """True if the symlink's resolved target is outside `root`.

    Uses realpath (not abspath) so symlinks pointing outside the source root are
    detected even when the textual path stays inside.
    """
    try:
        target = symlink.resolve()
    except OSError:
        # Unresolvable symlink (dangling or permission issue) — treat as escape to
        # be safe.
        return True
    try:
        root_resolved = root.resolve()
    except OSError:
        return True
    try:
        target.relative_to(root_resolved)
    except ValueError:
        return True
    return False


def _safety_ignore(directory: str, names: list[str]) -> list[str]:
    """shutil.copytree `ignore` callback: return names to skip under safety list."""
    base = Path(directory)
    out: list[str] = []
    for name in names:
        rel = str(base / name).replace(os.sep, "/")
        if name in DEFAULT_SKIP_FILES:
            out.append(name)
            continue
        # Check the relative form: directory/basename
        if name in DEFAULT_SKIP_DIRS:
            out.append(name)
            continue
        if matches_skip(rel):
            out.append(name)
    return out


def warn_skipped(result: CopyResult) -> None:
    """Emit a warning for a skipped CopyResult."""
    if result.copied:
        return
    if result.reason == "missing":
        warn(f"source not found: {result.src}")
    elif result.reason == "symlink-escape":
        warn(f"skipped symlink that points outside source: {result.src}")
    else:
        warn(f"skipped {result.src}: {result.reason}")
