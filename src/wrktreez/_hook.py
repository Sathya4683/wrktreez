"""WorktreeCreate hook entry point.

Claude Code calls this when a worktree is being created via `--worktree` or
`isolation: "worktree"`. The hook:

1. Reads the JSON payload from stdin (common fields like `cwd`, plus `name`).
2. Runs `git worktree add` itself (the WorktreeCreate hook REPLACES default git
   behavior — Claude won't create the worktree for us).
3. Runs `wrktreez sync` to copy configured files into the new worktree.
4. Prints the worktree path on stdout (Claude consumes this as the worktree location).
5. If sync fails, removes the orphan worktree before re-raising.

All logging goes to stderr; stdout is reserved for the path.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from wrktreez.log import error, info
from wrktreez.sync import run as sync_run


def main() -> int:  # noqa: PLR0911
    """Read JSON from stdin, create worktree, sync files, print path. Returns exit code."""
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as e:
        error(f"hook received invalid JSON on stdin: {e}")
        return 1

    name = payload.get("name")
    cwd_raw = payload.get("cwd")
    if not name or not isinstance(name, str):
        error("hook payload missing `name`")
        return 1
    if not cwd_raw or not isinstance(cwd_raw, str):
        error("hook payload missing `cwd`")
        return 1

    cwd = Path(cwd_raw).resolve()
    worktree_path = cwd / ".claude" / "worktrees" / name
    branch = f"worktree-{name}"

    info(f"creating worktree {name} at {worktree_path}")
    try:
        _run_git(
            cwd,
            ["worktree", "add", str(worktree_path), "-b", branch],
        )
    except subprocess.CalledProcessError as e:
        error(f"git worktree add failed: {e.stderr.strip()}")
        return 1

    # Delegate the copy work to wrktreez.sync. Sync warns on recoverable errors
    # (missing source, skipped symlinks) and only exits non-zero on hard failures.
    try:
        sync_run(source=str(cwd), dest=str(worktree_path), dry_run=False)
    except SystemExit as e:
        # sync.run is a regular function but exit codes propagate via SystemExit when
        # the function is called directly (no argparse involved). Guard against that.
        sync_code = e.code if isinstance(e.code, int) else 1
        if sync_code != 0:
            _cleanup_orphan_worktree(cwd, worktree_path)
            error(f"sync failed (exit {sync_code}); removed orphan worktree {worktree_path}")
            return 1
    except Exception as e:
        _cleanup_orphan_worktree(cwd, worktree_path)
        error(f"sync crashed: {e}; removed orphan worktree {worktree_path}")
        return 1

    # Claude Code consumes this stdout as the worktree path.
    print(worktree_path)
    return 0


def _run_git(cwd: Path, args: list[str]) -> None:
    """Run a git command in `cwd`. Raises CalledProcessError on non-zero exit."""
    cmd = ["git", "-C", str(cwd), *args]
    subprocess.run(cmd, check=True, capture_output=True)


def _cleanup_orphan_worktree(cwd: Path, worktree_path: Path) -> None:
    """Best-effort cleanup when sync fails after `git worktree add` succeeded."""
    try:
        _run_git(cwd, ["worktree", "remove", "--force", str(worktree_path)])
    except subprocess.CalledProcessError:
        # If removal fails, log but don't raise — we're already in an error path.
        error(f"failed to clean up orphan worktree {worktree_path}")


if __name__ == "__main__":
    # Allows `python3 -m wrktreez._hook` to run the hook directly (the form
    # written into .claude/settings.json).
    sys.exit(main())
