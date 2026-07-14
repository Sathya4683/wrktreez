"""Default safety skip-list for `copy: all`.

Defines directories and files that are NEVER copied regardless of mode, because they
would either (a) interfere with Git, (b) blow up worktree size with generated content,
or (c) cause confusion if copied (e.g. wrktreez.yaml itself).
"""

from __future__ import annotations

from pathlib import PurePosixPath


# Directories that are skipped wholesale (any path whose first segment is in this set,
# OR any path with a segment equal to one of these).
DEFAULT_SKIP_DIRS: frozenset[str] = frozenset(
    {
        # Version control + Claude Code state
        ".git",
        ".claude",
        # Python
        ".venv",
        "venv",
        "env",
        "__pycache__",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".hypothesis",
        ".coverage",
        # Node / JS
        "node_modules",
        ".next",
        ".nuxt",
        ".svelte-kit",
        ".parcel-cache",
        ".docusaurus",
        ".pnpm-store",
        ".yarn",
        ".bun",
        # Build outputs (generic)
        "dist",
        "build",
        "out",
        "coverage",
        "playwright-report",
        "test-results",
        # IDEs / OS junk
        ".idea",
        ".vscode",
        ".DS_Store",
        # Language ecosystems
        "target",  # Rust
        ".gradle",  # Kotlin/Java
        ".terraform",  # Terraform
        ".serverless",  # Serverless Framework
        "vendor",  # Go, PHP
    },
)


# Files that are skipped wherever they appear.
DEFAULT_SKIP_FILES: frozenset[str] = frozenset(
    {
        ".DS_Store",
        "Thumbs.db",
        # Never copy our own config or the deprecated .worktreeinclude
        # into a new worktree — re-running sync from inside it would
        # otherwise pick up the wrong config.
        "wrktreez.yaml",
        ".wrktreez.yaml",
        ".worktreeinclude",
    },
)


def matches_skip(rel_path: str) -> bool:
    """Return True if `rel_path` should be skipped under the default safety list.

    `rel_path` is a POSIX-style relative path (use forward slashes).

    A path is skipped if ANY segment matches DEFAULT_SKIP_DIRS or the final segment
    matches DEFAULT_SKIP_FILES. Note: `.env` is intentionally NOT in DEFAULT_SKIP_DIRS
    because it would also match the user's environment file `.env`.
    """
    if not rel_path:
        return True
    parts = PurePosixPath(rel_path).parts
    if not parts:
        return True
    if parts[-1] in DEFAULT_SKIP_FILES:
        return True
    return any(part in DEFAULT_SKIP_DIRS for part in parts)
