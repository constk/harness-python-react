"""Tests for `.github/scripts/check_tests_present.py`."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterable

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / ".github" / "scripts" / "check_tests_present.py"


def _load_script() -> Any:
    spec = importlib.util.spec_from_file_location("check_tests_present", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        msg = f"Could not load script at {SCRIPT_PATH}"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


ctp = _load_script()


# ---------- commit_type_prefix ----------


@pytest.mark.parametrize(
    "title,expected",
    [
        ("feat: add tool", "feat"),
        ("fix: handle empty list", "fix"),
        ("chore(api): rename module", "chore"),
        ("docs: update readme", "docs"),
        ("test: add coverage", "test"),
        ("refactor: split module", "refactor"),
        ("release: v1.2.3", "release"),
        ("feat!: breaking change", "feat"),
        ("FEAT: case-insensitive", "feat"),
        ("  feat: leading-spaces", "feat"),
        ("no-prefix subject only", None),
        ("", None),
        (None, None),
    ],
)
def test_commit_type_prefix(title: str | None, expected: str | None) -> None:
    assert ctp.commit_type_prefix(title) == expected


# ---------- changed_files (via stub) ----------


def test_changed_files_filters_blank_lines(monkeypatch: pytest.MonkeyPatch) -> None:
    """Empty lines in git output are filtered out."""

    def fake_check_output(*_: Any, **__: Any) -> str:
        return "src/api/main.py\n\ntests/test_api.py\n"

    monkeypatch.setattr(ctp.subprocess, "check_output", fake_check_output)
    assert ctp.changed_files("develop") == ["src/api/main.py", "tests/test_api.py"]


def test_changed_files_propagates_git_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A git error becomes a RuntimeError with a context-rich message."""

    def fake_check_output(*_: Any, **__: Any) -> str:
        raise ctp.subprocess.CalledProcessError(
            128, ["git"], stderr="bad object origin/develop"
        )

    monkeypatch.setattr(ctp.subprocess, "check_output", fake_check_output)
    with pytest.raises(RuntimeError, match="bad object origin/develop"):
        ctp.changed_files("develop")


# ---------- main() end-to-end ----------


def _set_event_payload(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, title: str
) -> None:
    event_file = tmp_path / "event.json"
    event_file.write_text(
        json.dumps({"pull_request": {"title": title}}), encoding="utf-8"
    )
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_file))


def _stub_changed_files(monkeypatch: pytest.MonkeyPatch, files: Iterable[str]) -> None:
    monkeypatch.setattr(ctp, "changed_files", lambda _base_ref: list(files))


def test_main_no_src_changes_passes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, tmp_path, "feat: docs-only change")
    _stub_changed_files(monkeypatch, ["docs/README.md", ".github/workflows/ci.yml"])

    assert ctp.main() == 0
    assert "gate not applicable" in capsys.readouterr().out


def test_main_src_and_tests_changed_passes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, tmp_path, "feat: new tool")
    _stub_changed_files(monkeypatch, ["src/tools/new.py", "tests/test_new.py"])

    assert ctp.main() == 0
    out = capsys.readouterr().out
    assert "tests/ also touched" in out


@pytest.mark.parametrize("prefix_title", ["feat: x", "fix: y", "FIX: z"])
def test_main_feat_or_fix_without_tests_blocks(
    prefix_title: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, tmp_path, prefix_title)
    _stub_changed_files(monkeypatch, ["src/api/routes.py"])

    assert ctp.main() == 1
    err = capsys.readouterr().out
    assert "::error::" in err
    assert "Testing Policy" in err


@pytest.mark.parametrize(
    "prefix_title", ["chore: x", "docs: y", "refactor: z", "test: a", "release: b"]
)
def test_main_warn_only_prefixes_pass(
    prefix_title: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, tmp_path, prefix_title)
    _stub_changed_files(monkeypatch, ["src/api/routes.py"])

    assert ctp.main() == 0
    out = capsys.readouterr().out
    assert "::warning::" in out


def test_main_unknown_prefix_warns(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """No conventional prefix → warn-only (Lint PR title is the prefix gate)."""
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, tmp_path, "no prefix at all")
    _stub_changed_files(monkeypatch, ["src/api/routes.py"])

    assert ctp.main() == 0
    out = capsys.readouterr().out
    assert "prefix not recognised" in out


def test_main_excludes_non_python_src_changes(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Non-Python files under src/ shouldn't trigger the gate."""
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, tmp_path, "feat: copy a fixture")
    _stub_changed_files(monkeypatch, ["src/api/README.md", "src/data/sample.csv"])

    assert ctp.main() == 0
    assert "gate not applicable" in capsys.readouterr().out


def test_main_no_base_ref_skips(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)
    assert ctp.main() == 0
    assert "skipping" in capsys.readouterr().out


def test_main_git_failure_exits_2(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, tmp_path, "feat: x")

    def boom(_base_ref: str) -> list[str]:
        msg = "git fetch failed"
        raise RuntimeError(msg)

    monkeypatch.setattr(ctp, "changed_files", boom)
    assert ctp.main() == 2
    assert "::error::" in capsys.readouterr().out
