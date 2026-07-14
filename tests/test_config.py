"""Tests for wrktreez.config — YAML loading and validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from wrktreez.config import ALL, Config, ConfigError, find_config, load


def test_load_minimal_explicit(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy:\n  - .env\n  - .env.example\n")
    cfg = load(cfg_path)
    assert cfg.copy == [".env", ".env.example"]
    assert cfg.is_copy_all is False


def test_load_all_keyword(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy: all\n")
    cfg = load(cfg_path)
    assert cfg.copy == [ALL]
    assert cfg.is_copy_all is True


def test_load_with_globs(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy:\n  - .env\n  - prompts/**\n  - docs/**\n")
    cfg = load(cfg_path)
    assert cfg.copy == [".env", "prompts/**", "docs/**"]


def test_yaml_error_includes_line_number(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy:\n  - .env\n  bad\n  - .env.example\n")
    with pytest.raises(ConfigError) as ei:
        load(cfg_path)
    msg = str(ei.value)
    assert "line" in msg


def test_unknown_top_level_key_rejected(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copys: all\n")  # typo
    with pytest.raises(ConfigError, match="unknown top-level key"):
        load(cfg_path)


def test_missing_copy_key_rejected(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("{}\n")
    with pytest.raises(ConfigError, match="missing required key"):
        load(cfg_path)


def test_top_level_must_be_mapping(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("- just a list\n")
    with pytest.raises(ConfigError, match="top-level must be a mapping"):
        load(cfg_path)


def test_copy_must_be_nonempty_list(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy: []\n")
    with pytest.raises(ConfigError, match="at least one entry"):
        load(cfg_path)


def test_copy_with_all_keyword_rejects_extra_entries(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy:\n  - .env\n  - all\n")
    with pytest.raises(ConfigError, match="cannot be combined"):
        load(cfg_path)


def test_copy_with_unknown_string_rejected(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy: everything\n")
    with pytest.raises(ConfigError, match="not a recognized keyword"):
        load(cfg_path)


def test_copy_with_non_string_entries_rejected(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy:\n  - .env\n  - 42\n")
    with pytest.raises(ConfigError, match="must be a string"):
        load(cfg_path)


def test_copy_rejects_empty_entry(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text('copy:\n  - .env\n  - ""\n')
    with pytest.raises(ConfigError, match="must not be empty"):
        load(cfg_path)


def test_copy_rejects_absolute_paths(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy:\n  - /etc/passwd\n")
    with pytest.raises(ConfigError, match="must be relative"):
        load(cfg_path)


def test_copy_rejects_dotdot(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy:\n  - ../etc/passwd\n")
    with pytest.raises(ConfigError, match="must not contain"):
        load(cfg_path)


def test_copy_rejects_dotdot_segment(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy:\n  - foo/../bar\n")
    with pytest.raises(ConfigError, match="must not contain"):
        load(cfg_path)


def test_copy_rejects_dotdot_in_glob(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy:\n  - prompts/../**\n")
    with pytest.raises(ConfigError, match="must not contain"):
        load(cfg_path)


def test_load_searches_parent_dirs(tmp_path: Path, monkeypatch) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy: [.env]\n")
    subdir = tmp_path / "sub" / "deeper"
    subdir.mkdir(parents=True)
    monkeypatch.chdir(subdir)
    cfg = load(None)
    assert cfg.copy == [".env"]


def test_find_config_walks_up(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy: [.env]\n")
    subdir = tmp_path / "a" / "b" / "c"
    subdir.mkdir(parents=True)
    found = find_config(subdir)
    assert found == cfg_path


def test_find_config_returns_none_when_missing(tmp_path: Path) -> None:
    found = find_config(tmp_path)
    assert found is None


def test_load_with_no_path_search_returns_none(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ConfigError, match=r"no wrktreez\.yaml found"):
        load(None)


def test_config_round_trips_via_to_yaml_string(tmp_path: Path) -> None:
    cfg_path = tmp_path / "wrktreez.yaml"
    cfg_path.write_text("copy:\n  - .env\n  - prompts/**\n")
    cfg = load(cfg_path)
    out = cfg.to_yaml_string()
    assert "copy:" in out
    assert ".env" in out
    assert "prompts/**" in out


def test_config_repr_is_informative() -> None:
    cfg = Config([".env", ".env.example"])
    assert ".env" in repr(cfg)
