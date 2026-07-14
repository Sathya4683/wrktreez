"""YAML config loading and validation for wrktreez.yaml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


class ConfigError(Exception):
    """Raised when wrktreez.yaml is missing or invalid."""


# Sentinel for `copy: all`
ALL = "all"

# Top-level keys we recognize. Anything else is a typo (rejected loudly).
ALLOWED_TOP_LEVEL_KEYS = frozenset({"copy"})


class Config:
    """Validated representation of wrktreez.yaml.

    Attributes:
        copy: A non-empty list of relative paths/globs. Exactly one entry may be the
            literal "all", in which case `is_copy_all` is True and the rest of the
            list (if any) is ignored.
    """

    def __init__(self, copy_entries: list[str]) -> None:
        if not copy_entries:
            raise ConfigError("`copy` must contain at least one entry")
        self.copy = copy_entries
        self.is_copy_all: bool = copy_entries == [ALL]

    def to_yaml_string(self) -> str:
        return yaml.safe_dump(
            {"copy": self.copy},
            default_flow_style=False,
            sort_keys=False,
        ).rstrip()

    def __repr__(self) -> str:
        return f"Config(copy={self.copy!r})"


def find_config(start: Path) -> Path | None:
    """Find wrktreez.yaml starting from `start` and walking up."""
    cursor = start.resolve()
    for parent in (cursor, *cursor.parents):
        candidate = parent / "wrktreez.yaml"
        if candidate.is_file():
            return candidate
    return None


def load(path: Path | None = None) -> Config:
    """Load and validate wrktreez.yaml. Raises ConfigError on any problem.

    When `path` is None, searches for `wrktreez.yaml` starting from cwd and walking up.
    """
    if path is None:
        path = find_config(Path.cwd())
        if path is None:
            raise ConfigError(
                "no wrktreez.yaml found in this directory or any parent (run `wrktreez init` first)",
            )

    try:
        text = path.read_text(encoding="utf-8")
    except OSError as e:
        raise ConfigError(f"could not read {path}: {e}") from e

    raw = _safe_load_yaml(text, source=path)
    validated = _validate_top_level(raw)
    entries = _validate_copy(validated["copy"])
    return Config(entries)


def _safe_load_yaml(text: str, source: Path) -> Any:
    """Load YAML, surfacing line numbers from PyYAML's Mark."""
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        if mark is not None:
            line = mark.line + 1
            col = mark.column + 1
            raise ConfigError(f"{source}: parse error at line {line}, column {col}: {e}") from e
        raise ConfigError(f"{source}: parse error: {e}") from e


def _validate_top_level(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ConfigError(
            f"top-level must be a mapping (got {type(raw).__name__}); expected at least a `copy:` key",
        )
    unknown = set(raw.keys()) - ALLOWED_TOP_LEVEL_KEYS
    if unknown:
        keys = ", ".join(sorted(unknown))
        raise ConfigError(f"unknown top-level key(s): {keys}")
    if "copy" not in raw:
        raise ConfigError("missing required key: `copy`")
    return raw


def _validate_copy(value: Any) -> list[str]:
    """Validate the `copy` field. Returns a normalized list of entries."""
    if isinstance(value, str):
        if value != ALL:
            raise ConfigError(
                f"`copy: {value!r}` is not a recognized keyword; "
                f"only {ALL!r} is allowed as a string value (otherwise `copy` must be a list)",
            )
        return [ALL]
    if not isinstance(value, list):
        raise ConfigError(
            f"`copy` must be a list of paths or the string {ALL!r} (got {type(value).__name__})",
        )
    if not value:
        raise ConfigError("`copy` must contain at least one entry")
    if ALL in value:
        return _validate_copy_with_all(value)
    return _validate_copy_entries(value)


def _validate_copy_with_all(value: list[Any]) -> list[str]:
    if len(value) > 1:
        extra = [v for v in value if v != ALL]
        raise ConfigError(
            f"`copy: {ALL}` is a mode keyword and cannot be combined with explicit entries; "
            f"remove these: {extra}",
        )
    return [ALL]


def _validate_copy_entries(value: list[Any]) -> list[str]:
    out: list[str] = []
    for entry in value:
        out.append(_validate_one_entry(entry))
    return out


def _validate_one_entry(entry: Any) -> str:
    if not isinstance(entry, str):
        raise ConfigError(
            f"every `copy` entry must be a string (got {type(entry).__name__}: {entry!r})",
        )
    if not entry.strip():
        raise ConfigError("`copy` entries must not be empty")
    if entry.startswith("/"):
        raise ConfigError(
            f"`copy` entries must be relative paths (no leading `/`): {entry!r}",
        )
    for segment in entry.replace("\\", "/").split("/"):
        if segment == "..":
            raise ConfigError(
                f"`copy` entries must not contain `..` segments: {entry!r}",
            )
    return entry
