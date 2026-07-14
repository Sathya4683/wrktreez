"""Sync orchestrator: load config, build file list, copy to destination.

`wrktreez sync --source SRC --dest DEST` reads `wrktreez.yaml` from SRC and copies
the listed files into DEST. Recovers gracefully from missing source files and
symlink-escapes (warning only) but fails loudly on hard errors (missing config,
git failure).
"""

from __future__ import annotations

import fnmatch
from pathlib import Path

from wrktreez import config
from wrktreez.config import Config, ConfigError
from wrktreez.copy import copy_path, warn_skipped
from wrktreez.listing import ListingError, untracked_files
from wrktreez.log import error, info, warn


def run(source: str | None, dest: str | None, dry_run: bool) -> int:  # noqa: PLR0911
    """Sync from `source` to `dest`. Returns process exit code."""
    if not source:
        error("--source is required (or run from a directory containing wrktreez.yaml)")
        return 2
    if not dest:
        error("--dest is required")
        return 2

    src_root = Path(source).resolve()
    dst_root = Path(dest).resolve()

    if not src_root.is_dir():
        error(f"--source is not a directory: {src_root}")
        return 1
    if not dst_root.is_dir():
        error(f"--dest is not a directory: {dst_root}")
        return 1

    cfg_path = src_root / "wrktreez.yaml"
    try:
        cfg = config.load(cfg_path)
    except ConfigError as e:
        error(str(e))
        return 1

    rels = _resolve_copy_targets(src_root, cfg)
    if not rels:
        warn("nothing to copy")
        return 0

    if dry_run:
        info(f"would copy {len(rels)} item(s) to {dst_root}:")
    else:
        info(f"copying {len(rels)} item(s) to {dst_root}...")

    copied = 0
    skipped = 0
    for rel in rels:
        if dry_run:
            info(f"  would copy: {rel}")
            copied += 1
            continue
        result = copy_path(src_root, dst_root, rel, dry_run=False)
        if result.copied:
            copied += 1
        else:
            warn_skipped(result)
            skipped += 1

    info(f"done: copied {copied}, skipped {skipped}")
    return 0


def _resolve_copy_targets(src_root: Path, cfg: Config) -> list[str]:
    """Return the de-duplicated, sorted list of relative paths to copy."""
    if cfg.is_copy_all:
        try:
            return untracked_files(src_root)
        except ListingError as e:
            # We don't have wrktreez.yaml if this fails — but cfg came from one, so
            # this is an actual git failure, not a config issue.
            error(str(e))
            return []

    seen: set[str] = set()
    out: list[str] = []
    for pattern in cfg.copy:
        for rel in _expand_pattern(src_root, pattern):
            if rel not in seen:
                seen.add(rel)
                out.append(rel)
    return sorted(out)


def _expand_pattern(src_root: Path, pattern: str) -> list[str]:
    """Expand a user-supplied pattern against `src_root`. Supports globs and `**`.

    If `pattern` is a literal path (no glob meta-chars) and exists, returns [pattern].
    If `pattern` contains glob meta-chars, returns every matching relative path.
    If `pattern` is a directory path (no glob), returns [pattern] and the caller
    will recursively copy it.
    """
    glob_chars = set("*?[")
    if not any(c in pattern for c in glob_chars):
        return [pattern]

    # fnmatch doesn't support `**` natively; pathlib's glob does. We delegate.
    matches: list[str] = []
    for match in src_root.glob(pattern):
        rel = match.relative_to(src_root).as_posix()
        matches.append(rel)
    # Fallback: also try fnmatch for `**` patterns that pathlib.glob misses.
    if not matches and "**" in pattern:
        matches.extend(_fnmatch_walk(src_root, pattern))
    return matches


def _fnmatch_walk(src_root: Path, pattern: str) -> list[str]:
    """Fallback glob walker using fnmatch.fnmatch; handles `**` recursively."""
    out: list[str] = []
    parts = pattern.split("/")
    if not _match_recursive(src_root, parts, out, []):
        pass
    return out


def _match_recursive(root: Path, parts: list[str], out: list[str], accumulated: list[str]) -> bool:
    """Walk `root` matching `parts`; append relative matches to `out`."""
    found = False
    if not parts:
        rel = "/".join(accumulated) if accumulated else ""
        if rel:
            out.append(rel)
        return True

    head, *rest = parts
    if head == "**":
        # Zero-or-more directory segments: try matching rest here (zero), then recurse
        # into each subdirectory (one or more).
        if _match_recursive(root, rest, out, accumulated):
            found = True
        for entry in sorted(root.iterdir()):
            if entry.is_dir() and _match_recursive(
                entry, rest, out, [*accumulated, entry.name]
            ):
                found = True
    else:
        for entry in sorted(root.iterdir()):
            if fnmatch.fnmatch(entry.name, head):
                if not rest:
                    out.append("/".join([*accumulated, entry.name]))
                    found = True
                elif entry.is_dir() and _match_recursive(
                    entry, rest, out, [*accumulated, entry.name]
                ):
                    found = True
    return found
