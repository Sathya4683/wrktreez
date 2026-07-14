"""YAML config loading and validation for wrktreez.yaml."""

from __future__ import annotations

from pathlib import Path

import yaml


class ConfigError(Exception):
    """Raised when wrktreez.yaml is missing or invalid."""


class Config:
    """Validated representation of wrktreez.yaml."""

    copy: list[str]

    def __init__(self, copy_entries: list[str]) -> None:
        self.copy = copy_entries

    def to_yaml_string(self) -> str:
        return yaml.safe_dump(
            {"copy": self.copy},
            default_flow_style=False,
            sort_keys=False,
        ).rstrip()


def find_config(start: Path) -> Path | None:
    """Find wrktreez.yaml starting from `start` and walking up."""
    cursor = start.resolve()
    for parent in (cursor, *cursor.parents):
        candidate = parent / "wrktreez.yaml"
        if candidate.is_file():
            return candidate
    return None


def load(path: Path | None = None) -> Config:
    """Load and validate wrktreez.yaml. Raises ConfigError on any problem."""
    raise NotImplementedError("config.load will be implemented in the next commit")
