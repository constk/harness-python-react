"""Tests for .github/scripts/extract_changelog_section.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / ".github"
    / "scripts"
    / "extract_changelog_section.py"
)


def _load() -> object:
    spec = importlib.util.spec_from_file_location("extract_changelog_section", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def extract_mod() -> object:
    return _load()


SAMPLE = """# Changelog

## [Unreleased]

## [0.2.29] - 2026-12-04

### Added

- Thing one
- Thing two

## [0.2.25] - 2026-12-04

### Notes

- Old stuff
"""


def test_extract_middle_section(extract_mod: object) -> None:
    section = extract_mod.extract_section(SAMPLE, "0.2.29")  # type: ignore[attr-defined]
    assert section is not None
    assert section.startswith("## [0.2.29] - 2026-12-04")
    assert "Thing one" in section
    assert "0.2.25" not in section
    assert "Unreleased" not in section


def test_extract_missing_version(extract_mod: object) -> None:
    assert extract_mod.extract_section(SAMPLE, "9.9.9") is None  # type: ignore[attr-defined]


def test_cli_writes_output(
    extract_mod: object, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    changelog = tmp_path / "CHANGELOG.md"
    changelog.write_text(SAMPLE, encoding="utf-8")
    out = tmp_path / "notes.md"
    monkeypatch.chdir(tmp_path)
    rc = extract_mod.main(  # type: ignore[attr-defined]
        ["--version", "0.2.29", "--changelog", str(changelog), "--output", str(out)]
    )
    assert rc == 0
    text = out.read_text(encoding="utf-8")
    assert "## [0.2.29]" in text
    assert text.endswith("\n")
