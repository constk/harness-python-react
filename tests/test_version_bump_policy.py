"""Tests for `.github/scripts/version_bump_policy.py` — the pure bump rules."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

SCRIPT_PATH = (
    Path(__file__).resolve().parent.parent
    / ".github"
    / "scripts"
    / "version_bump_policy.py"
)


def _load_script() -> Any:
    """Load the policy module by file path (it lives outside src/)."""
    spec = importlib.util.spec_from_file_location("version_bump_policy", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        msg = f"Could not load script at {SCRIPT_PATH}"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


vbp = _load_script()


# ---------- is_release_pr ----------


@pytest.mark.parametrize(
    "title,expected",
    [
        ("release: v1.6.5 — harness rollout", True),
        ("Release: v1.6.5", True),  # leading-cap accepted
        ("RELEASE: yes", True),
        ("  release: leading-spaces", True),
        ("feat: add a thing", False),
        ("fix: something", False),
        ("chore: release notes update", False),  # 'release' substring, wrong prefix
        ("", False),
        (None, False),
    ],
)
def test_is_release_pr(title: str | None, expected: bool) -> None:
    assert vbp.is_release_pr(title) is expected


# ---------- commit_type / parse_semver / latest_release ----------


@pytest.mark.parametrize(
    "title,expected",
    [
        ("feat: add a thing", "feat"),
        ("fix(api)!: break it", "fix"),
        ("Refactor: tidy", "refactor"),
        ("chore(deps): bump x", "chore"),
        ("no colon here", None),
        ("", None),
        (None, None),
    ],
)
def test_commit_type(title: str | None, expected: str | None) -> None:
    assert vbp.commit_type(title) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("v0.3.6", (0, 3, 6)),
        ("1.10.2", (1, 10, 2)),
        ("v1.0.0-rc1", None),
        ("latest", None),
    ],
)
def test_parse_semver(text: str, expected: tuple[int, int, int] | None) -> None:
    assert vbp.parse_semver(text) == expected


def test_latest_release_orders_numerically() -> None:
    assert vbp.latest_release(["v0.2.29", "v0.10.0", "v0.3.6", "vnext"]) == (0, 10, 0)


def test_latest_release_none_without_semver_tags() -> None:
    assert vbp.latest_release(["vnext", "build-1"]) is None


# ---------- project_table_changed ----------


def test_project_table_ignores_version_only_change() -> None:
    base = '[project]\nname = "x"\nversion = "1.0.0"\ndependencies = ["a"]\n'
    head = '[project]\nname = "x"\nversion = "1.0.1"\ndependencies = ["a"]\n'
    assert vbp.project_table_changed(base, head) is False


def test_project_table_detects_dependency_change() -> None:
    base = '[project]\nname = "x"\nversion = "1.0.0"\ndependencies = ["a"]\n'
    head = '[project]\nname = "x"\nversion = "1.0.0"\ndependencies = ["a", "b"]\n'
    assert vbp.project_table_changed(base, head) is True


def test_project_table_ignores_tool_config() -> None:
    base = '[project]\nname = "x"\n\n[tool.ruff]\nline-length = 88\n'
    head = '[project]\nname = "x"\n\n[tool.ruff]\nline-length = 100\n'
    assert vbp.project_table_changed(base, head) is False


# ---------- bump_requirement ----------


@pytest.mark.parametrize(
    "title,author,files,project_changed,required",
    [
        ("chore(deps): bump x", "dependabot[bot]", [".github/a.yml"], False, False),
        ("chore(deps): bump x", "dependabot[bot]", ["src/a.py"], False, True),
        ("chore: compose", "constk", ["frontend/Dockerfile"], False, True),
        ("chore: image", "constk", ["Dockerfile.prod"], False, True),
        ("chore: html", "constk", ["frontend/index.html"], False, True),
        ("chore: vite", "constk", ["frontend/vite.config.ts"], False, True),
        ("chore: icon", "constk", ["frontend/public/favicon.svg"], False, True),
        ("docs: tidy readme", "constk", ["README.md", "docs/X.md"], False, False),
        ("chore: ci tweak", "constk", [".github/workflows/ci.yml"], False, False),
        ("test: more cases", "constk", ["tests/test_a.py"], False, False),
        ("feat: add tool", "constk", ["docs/X.md"], False, True),
        ("fix: gate bug", "constk", [".github/scripts/x.py"], False, True),
        ("refactor: split", "constk", [], False, True),
        ("chore: touch src", "constk", ["src/api/routes.py"], False, True),
        ("chore: ui", "constk", ["frontend/src/App.tsx"], False, True),
        ("chore: lock", "constk", ["uv.lock"], False, True),
        ("chore: image", "constk", ["Dockerfile"], False, True),
        ("chore: npm", "constk", ["frontend/package.json"], False, True),
        ("chore: deps", "constk", ["pyproject.toml"], True, True),
        ("chore: ruff", "constk", ["pyproject.toml"], False, False),
        ("chore: near", "constk", ["srcfoo/a.py", "frontend/vite.ts"], False, False),
        (None, None, ["README.md"], False, False),
    ],
)
def test_bump_requirement(
    title: str | None,
    author: str | None,
    files: list[str],
    project_changed: bool,
    required: bool,
) -> None:
    got, reason = vbp.bump_requirement(
        title, author, files, project_changed=project_changed
    )
    assert got is required
    assert reason


# ---------- is_ahead / version_is_ahead ----------


@pytest.mark.parametrize(
    ("head", "last", "minor", "expected"),
    [
        ((0, 3, 7), (0, 3, 6), False, True),
        ((0, 3, 6), (0, 3, 6), False, False),
        ((0, 3, 7), (0, 3, 6), True, False),
        ((0, 4, 0), (0, 3, 6), True, True),
        ((1, 0, 0), (0, 9, 9), True, True),
    ],
)
def test_is_ahead(
    head: tuple[int, int, int],
    last: tuple[int, int, int],
    minor: bool,
    expected: bool,
) -> None:
    assert vbp.is_ahead(head, last, minor=minor) is expected


def test_version_is_ahead_feat_needs_minor(capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        vbp.version_is_ahead("0.3.7", "0.3.7", "develop", (0, 3, 6), minor=True)
        is False
    )
    assert "needs a MINOR bump" in capsys.readouterr().out


def test_version_is_ahead_prerelease_head_falls_back_to_base(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert vbp.version_is_ahead("0.4.0rc1", "0.3.7", "develop", (0, 3, 6)) is True
    assert "Version bumped: 0.3.7 -> 0.4.0rc1" in capsys.readouterr().out
