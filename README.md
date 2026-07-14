# wrktreez

Copy uncommitted local files (`.env`, prompt files, API docs, sample JSONs, local config) into Claude Code worktrees automatically.

## Why

Claude Code creates a fresh checkout for each worktree. Files you've intentionally never committed to Git (e.g. `.env`) don't get copied — you have to do it manually every time. `wrktreez` automates that.

## Install

```bash
pip install wrktreez
# or
uv tool install wrktreez
```

## Usage

```bash
cd your-project
wrktreez init              # creates wrktreez.yaml + installs the WorktreeCreate hook
wrktreez config show       # show effective config
```

Edit `wrktreez.yaml`:

```yaml
copy:
  - .env
  - .env.example
  - prompts/**
  - docs/**
  # or:
  - all                    # copy every untracked + gitignored file (with safety skip-list)
```

When you run `claude --worktree my-feature`, the hook fires and copies your listed files into the new worktree.

## Manual sync

```bash
wrktreez sync .claude/worktrees/my-feature
# or, to preview:
wrktreez sync --dry-run --source . --dest /tmp/worktree
```

## License

MIT
