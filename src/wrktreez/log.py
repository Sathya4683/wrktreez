"""Minimal stderr-only logger. No dependencies; consistent with the `tiny CLI` mandate."""

from __future__ import annotations

import sys


def info(msg: str) -> None:
    """Print an informational message to stderr."""
    print(f"wrktreez: {msg}", file=sys.stderr)


def warn(msg: str) -> None:
    """Print a warning to stderr."""
    print(f"wrktreez: warning: {msg}", file=sys.stderr)


def error(msg: str) -> None:
    """Print an error to stderr."""
    print(f"wrktreez: error: {msg}", file=sys.stderr)
