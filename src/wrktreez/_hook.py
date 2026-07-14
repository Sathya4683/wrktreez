"""Claude Code hook entry points.

Claude Code calls this for both `WorktreeCreate` and `WorktreeRemove` events.
We dispatch on `hook_event_name` from the JSON payload.

WorktreeCreate:
    1. Reads the JSON payload from stdin (common fields like `cwd`, plus `name`).
    2. Runs `git worktree add` itself (the hook REPLACES default git behavior).
    3. Runs `wrktreez sync` to copy configured files into the new worktree.
    4. Prints the worktree path on stdout (Claude consumes this).
    5. If sync fails, removes the orphan worktree before re-raising.

WorktreeRemove:
    1. Reads the JSON payload (same fields as WorktreeCreate).
    2. Runs `git worktree remove --force` to drop the worktree.
    3. Runs `git branch -D worktree-<name>` to drop the branch.
    Both steps are best-effort: a worktree that's already gone is not an error.

All logging goes to stderr; stdout is reserved for the WorktreeCreate path.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from wrktreez.log import error, info, warn
from wrktreez.sync import run as sync_run


def main() -> int:
    """Read JSON from stdin, dispatch to the right handler. Returns exit code."""
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as e:
        error(f"hook received invalid JSON on stdin: {e}")
        return 1

    event = payload.get("hook_event_name", "")
    if event == "WorktreeCreate":
        return _handle_worktree_create(payload)
    if event == "WorktreeRemove":
        return _handle_worktree_remove(payload)
    error(f"unsupported hook event: {event!r} (expected WorktreeCreate or WorktreeRemove)")
    return 1


def _handle_worktree_create(payload: dict) -> int:
    """Create the worktree, sync files, print path. Returns exit code."""
    name, cwd = _require_common_fields(payload)
    if name is None or cwd is None:
        return 1

    worktree_path = cwd / ".claude" / "worktrees" / name
    branch = f"worktree-{name}"

    info(f"creating worktree {name} at {worktree_path}")
    try:
        _run_git(cwd, ["worktree", "add", str(worktree_path), "-b", branch])
    except subprocess.CalledProcessError as e:
        error(f"git worktree add failed: {e.stderr.strip().decode()}")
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


def _handle_worktree_remove(payload: dict) -> int:
    """Remove the worktree + branch when Claude Code removes it. Best-effort."""
    name, cwd = _require_common_fields(payload)
    if name is None or cwd is None:
        return 1

    worktree_path = cwd / ".claude" / "worktrees" / name
    branch = f"worktree-{name}"

    # Best-effort: a missing worktree is fine (Claude may have already cleaned up).
    try:
        _run_git(cwd, ["worktree", "remove", "--force", str(worktree_path)])
        info(f"removed worktree {worktree_path}")
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.strip().decode()
        # Exit code 128 with "not a working tree" means already gone — not an error.
        if "not a working tree" in stderr or "does not exist" in stderr:
            info(f"worktree already gone: {worktree_path}")
        else:
            warn(f"worktree remove failed: {stderr}")

    # Best-effort branch cleanup.
    try:
        _run_git(cwd, ["branch", "-D", branch])
        info(f"deleted branch {branch}")
    except subprocess.CalledProcessError as e:
        stderr = e.stderr.strip().decode()
        if "not found" in stderr or "does not exist" in stderr:
            info(f"branch already gone: {branch}")
        else:
            warn(f"branch delete failed: {stderr}")

    return 0


def _require_common_fields(payload: dict) -> tuple[str | None, Path | None]:
    """Extract and validate `name` (str) and `cwd` (resolved Path). Logs errors."""
    name = payload.get("name")
    cwd_raw = payload.get("cwd")
    if not name or not isinstance(name, str):
        error("hook payload missing `name`")
        return None, None
    if not cwd_raw or not isinstance(cwd_raw, str):
        error("hook payload missing `cwd`")
        return None, None
    return name, Path(cwd_raw).resolve()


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
