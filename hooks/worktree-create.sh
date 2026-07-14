#!/usr/bin/env bash
# wrktreez bash fallback for the WorktreeCreate hook.
#
# The PRIMARY hook entry is a Python invocation written by `wrktreez init`
# directly into .claude/settings.json (e.g. `/usr/bin/python3 -m wrktreez._hook`).
# This script is kept as a fallback for users who prefer to register a shell
# script as the hook command.
#
# Both paths run the same Python logic in `wrktreez._hook.main`.

set -euo pipefail

# Prefer the `wrktreez` entry point on PATH (set up by `pip install` / `uv tool install`).
if command -v wrktreez >/dev/null 2>&1; then
  exec wrktreez _hook
fi

# Fallback: invoke via Python 3 if the entry point isn't on PATH.
if command -v python3 >/dev/null 2>&1; then
  exec python3 -m wrktreez._hook
fi

echo "wrktreez hook: neither 'wrktreez' nor 'python3' found on PATH" >&2
exit 1