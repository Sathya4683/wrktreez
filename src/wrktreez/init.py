"""Init command: write wrktreez.yaml + install hook + merge settings.json + .gitignore."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from importlib.resources import files
from pathlib import Path
from typing import Any

from wrktreez import config
from wrktreez.config import ConfigError
from wrktreez.log import error, info

# Marker comment used in .gitignore so re-runs are idempotent.
_GITIGNORE_MARKER = "# wrktreez"
_GITIGNORE_ENTRY = ".claude/worktrees/"


def run(path: str, force: bool) -> int:
    """Install wrktreez into `path` (default: cwd). Returns process exit code."""
    root = Path(path).resolve()
    if not root.is_dir():
        error(f"not a directory: {root}")
        return 1

    if not _is_git_repo(root):
        error(f"{root} is not a git repository (init must run inside a git repo)")
        return 1

    yaml_path = root / "wrktreez.yaml"
    _write_yaml(yaml_path, force=force)

    settings_path = root / ".claude" / "settings.json"
    _merge_settings(settings_path)

    _write_bash_fallback(root / ".claude" / "hooks" / "worktree-create.sh")

    _ensure_gitignore(root / ".gitignore")

    info(f"installed wrktreez in {root}")
    info(f"  - wrktreez.yaml: {yaml_path}")
    info(f"  - .claude/settings.json: {settings_path}")
    info("  - .claude/hooks/worktree-create.sh (bash fallback)")
    info("  - .gitignore: appended .claude/worktrees/")
    return 0


def _is_git_repo(root: Path) -> bool:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--git-dir"],
            check=True,
            capture_output=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
    return bool(result.stdout.strip())


def _write_yaml(yaml_path: Path, force: bool) -> None:
    """Write wrktreez.yaml with defaults if it doesn't exist."""
    if yaml_path.exists() and not force:
        info(f"wrktreez.yaml already exists at {yaml_path} (use --force to overwrite)")
        return
    default_cfg = config.Config([".env", ".env.example"])
    yaml_path.write_text(default_cfg.to_yaml_string() + "\n", encoding="utf-8")
    info(f"wrote {yaml_path}")


def _merge_settings(settings_path: Path) -> None:
    """Merge our WorktreeCreate + WorktreeRemove hooks into .claude/settings.json.

    Idempotent: re-running won't duplicate hook entries. Other hooks are preserved.
    """
    hook_entry = _build_hook_entry()

    existing: dict[str, Any] = {}
    if settings_path.exists():
        try:
            text = settings_path.read_text(encoding="utf-8")
            if text.strip():
                existing = json.loads(text)
        except json.JSONDecodeError as e:
            raise ConfigError(f"{settings_path} is not valid JSON: {e}") from e

    if existing.get("disableAllHooks"):
        raise ConfigError(
            f"{settings_path} has `disableAllHooks: true`; cannot install wrktreez hook",
        )

    hooks = existing.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise ConfigError(f"{settings_path} `hooks` must be an object")

    changed = False
    for event in ("WorktreeCreate", "WorktreeRemove"):
        if not _append_hook_if_missing(hooks, event, hook_entry):
            continue
        info(f"settings.json: added wrktreez {event} hook")
        changed = True

    if not changed:
        info("settings.json already contains wrktreez WorktreeCreate + WorktreeRemove hooks")
        return

    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(
        json.dumps(existing, indent=2, sort_keys=False) + "\n",
        encoding="utf-8",
    )
    info(f"updated {settings_path}")


def _append_hook_if_missing(hooks: dict[str, Any], event: str, candidate: dict[str, Any]) -> bool:
    """Append `candidate` to `hooks[event]` if not already present. Returns True if changed."""
    arr = hooks.get(event, [])
    if not isinstance(arr, list):
        raise ConfigError(f"`hooks.{event}` must be a list")
    if _already_has_hook(arr, candidate):
        return False
    arr.append(candidate)
    hooks[event] = arr
    return True


def _build_hook_entry() -> dict[str, Any]:
    """Build the hook entry that invokes our Python hook via the current interpreter.

    We bind to sys.executable so the entry works regardless of where the user
    installed wrktreez (pip, uv tool, pipx, project venv).
    """
    python = Path(sys.executable).as_posix()
    return {
        "hooks": [
            {
                "type": "command",
                "command": f"{python} -m wrktreez._hook",
            },
        ],
    }


def _already_has_hook(arr: list[Any], candidate: dict[str, Any]) -> bool:
    """True if `arr` already contains an entry equivalent to `candidate`."""
    cand_cmd = candidate["hooks"][0]["command"]
    for entry in arr:
        if not isinstance(entry, dict):
            continue
        for h in entry.get("hooks", []):
            if not isinstance(h, dict):
                continue
            if h.get("command") == cand_cmd:
                return True
    return False


def _write_bash_fallback(script_path: Path) -> None:
    """Write the bundled bash fallback that simply delegates to the Python hook."""
    script_path.parent.mkdir(parents=True, exist_ok=True)
    bundled = _bundled_bash_path()
    if bundled is None:
        # dev environment without the bundled file — write a minimal stub.
        script_path.write_text(
            "#!/usr/bin/env bash\n"
            "# wrktreez bash fallback (regenerate with `wrktreez init`)\n"
            "exec wrktreez _hook\n",
            encoding="utf-8",
        )
    else:
        shutil.copyfile(bundled, script_path)
    os.chmod(script_path, 0o755)
    info(f"wrote {script_path}")


def _bundled_bash_path() -> Path | None:
    """Return the path to the bundled bash script, or None if not available."""
    try:
        bundled = files("wrktreez._bundled").joinpath("worktree-create.sh")
        # `files()` returns a Traversable; convert to Path for shutil.copyfile.
        return Path(str(bundled)) if bundled.is_file() else None
    except (ModuleNotFoundError, FileNotFoundError):
        return None


def _ensure_gitignore(gitignore_path: Path) -> None:
    """Append `.claude/worktrees/` to .gitignore (idempotent)."""
    if gitignore_path.exists():
        text = gitignore_path.read_text(encoding="utf-8")
        if _GITIGNORE_ENTRY in text and _GITIGNORE_MARKER in text:
            return
        # Append.
        needs_newline = not text.endswith("\n")
        new = text + ("\n" if needs_newline else "") + f"{_GITIGNORE_MARKER}\n{_GITIGNORE_ENTRY}\n"
        gitignore_path.write_text(new, encoding="utf-8")
    else:
        gitignore_path.parent.mkdir(parents=True, exist_ok=True)
        gitignore_path.write_text(f"{_GITIGNORE_MARKER}\n{_GITIGNORE_ENTRY}\n", encoding="utf-8")
    info(f"appended to {gitignore_path}")
