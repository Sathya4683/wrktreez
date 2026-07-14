"""File listing for `copy: all` mode — uses git ls-files (not Python walk).

Why git and not os.walk:
- Correct .gitignore semantics (including nested .gitignore)
- Never descends into .git/ (no packfile explosion)
- -z is path-safe (newlines in filenames)
- --directory collapses untracked directory contents (so .venv shows once, not as
  thousands of entries)
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from wrktreez.skip import matches_skip


class ListingError(Exception):
    """Raised when we can't list files in the source directory."""


def untracked_files(source: Path) -> list[str]:
    """Return relative paths to every untracked + gitignored file in `source`.

    Combines `git ls-files --others --exclude-standard` (untracked-not-ignored)
    and the same with `--ignored` (untracked-and-ignored). Applies the safety
    skip-list as a post-filter. Sorted for deterministic output.

    Raises ListingError if `source` is not in a git repository or git fails.
    """
    base = [
        "git",
        "-C",
        str(source),
        "ls-files",
        "--others",
        "--exclude-standard",
        "--directory",
        "--no-empty-directory",
        "-z",
    ]
    try:
        untracked = _read_ls_files(base)
        ignored = _read_ls_files([*base, "--ignored"])
    except subprocess.CalledProcessError as e:
        raise ListingError(
            f"`git ls-files` failed in {source}: {e.stderr.decode('utf-8', errors='replace').strip()}",
        ) from e

    combined = set(untracked) | set(ignored)
    return sorted(p for p in combined if not matches_skip(p))


def _read_ls_files(cmd: list[str]) -> list[str]:
    out = subprocess.run(cmd, check=True, capture_output=True).stdout
    return [p.decode("utf-8") for p in out.split(b"\x00") if p]
