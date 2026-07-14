"""Command-line interface entry point."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import wrktreez
from wrktreez import _hook, config, init, sync
from wrktreez.config import ConfigError
from wrktreez.log import error


def main(argv: list[str] | None = None) -> int:
    """Run the wrktreez CLI. Returns the process exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    # Internal entry point used by the WorktreeCreate hook — dispatch before argparse
    # so it doesn't pollute --help output.
    if argv and argv[0] == "_hook":
        return _hook.main()

    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    return _dispatch(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="wrktreez",
        description="Copy uncommitted local files into Claude Code worktrees automatically.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"wrktreez {wrktreez.__version__}",
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    p_init = sub.add_parser("init", help="Install wrktreez.yaml and the WorktreeCreate hook")
    p_init.add_argument(
        "path",
        nargs="?",
        default=".",
        help="Project root (default: current directory)",
    )
    p_init.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing wrktreez.yaml",
    )

    p_sync = sub.add_parser("sync", help="Copy configured files to a worktree")
    p_sync.add_argument(
        "dest",
        nargs="?",
        default=None,
        help="Destination directory (default: current directory)",
    )
    p_sync.add_argument(
        "--source",
        help="Source directory containing wrktreez.yaml (default: cwd)",
    )
    p_sync.add_argument(
        "--dest",
        dest="dest_flag",
        help="Destination directory (overrides positional)",
    )
    p_sync.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be copied without copying",
    )

    p_config = sub.add_parser("config", help="Inspect wrktreez configuration")
    p_config_sub = p_config.add_subparsers(dest="config_command", metavar="WHAT")
    p_config_sub.required = True
    p_config_sub.add_parser("show", help="Print effective config")
    p_config_sub.add_parser("path", help="Print path to wrktreez.yaml")

    return parser


def _dispatch(args: argparse.Namespace) -> int:
    if args.command == "init":
        return init.run(args.path, force=args.force)
    if args.command == "sync":
        dest = args.dest_flag or args.dest
        return sync.run(source=args.source, dest=dest, dry_run=args.dry_run)
    if args.command == "config":
        return _run_config(args)
    error(f"unknown command: {args.command}")
    return 2


def _run_config(args: argparse.Namespace) -> int:
    if args.config_command == "show":
        try:
            cfg = config.load()
        except ConfigError as e:
            error(str(e))
            return 1
        print(cfg.to_yaml_string())
        return 0
    if args.config_command == "path":
        path = config.find_config(Path.cwd())
        if path is None:
            error("no wrktreez.yaml found (run `wrktreez init` first)")
            return 1
        print(path)
        return 0
    error(f"unknown config subcommand: {args.config_command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
