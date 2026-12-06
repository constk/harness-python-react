"""Tests for `.github/scripts/check_version_bump.py` — parsers and bump policy.

`main()` runs end-to-end with git and the GitHub event payload stubbed.
Error and exit-code paths live in `test_check_version_bump_errors.py`; the
pure rules in `test_version_bump_policy.py`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests._version_bump_support import (
    cvb,
    pyproject_text,
    set_event_payload,
    stub_git,
    write_repo,
)

if TYPE_CHECKING:
    from pathlib import Path

# ---------- pyproject_version ----------


def test_pyproject_version_extracts_string() -> None:
    text = '[project]\nname = "harness-python-react"\nversion = "1.6.5"\n'
    assert cvb.pyproject_version(text) == "1.6.5"


def test_pyproject_version_missing_raises() -> None:
    with pytest.raises(ValueError, match="version not found"):
        cvb.pyproject_version('[project]\nname = "harness-python-react"\n')


def test_pyproject_version_empty_raises() -> None:
    with pytest.raises(ValueError, match="version not found"):
        cvb.pyproject_version('[project]\nversion = ""\n')


# ---------- uv_lock_self_version ----------


def test_uv_lock_self_version_extracts() -> None:
    lock = (
        '[[package]]\nname = "annotated-doc"\nversion = "0.0.4"\n\n'
        '[[package]]\nname = "harness-python-react"\nversion = "1.6.5"\n'
        'source = { editable = "." }\n'
    )
    assert cvb.uv_lock_self_version(lock) == "1.6.5"


def test_uv_lock_self_version_missing_raises() -> None:
    with pytest.raises(ValueError, match="harness-python-react"):
        cvb.uv_lock_self_version('[[package]]\nname = "fastapi"\nversion = "0.100"\n')


# ---------- main() end-to-end ----------


@pytest.fixture
def fake_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return write_repo(tmp_path, monkeypatch)


@pytest.mark.parametrize(
    ("title", "author", "base", "files", "tags", "rc", "expected"),
    [
        pytest.param(
            "fix: add thing",
            "constk",
            "1.6.5",
            ["src/a.py"],
            ["v1.6.5"],
            0,
            "1.6.6 is ahead of release v1.6.5",
            id="ahead-of-release",
        ),
        pytest.param(
            "feat: add thing",
            "constk",
            "1.6.6",
            ["src/a.py"],
            ["v1.6.5"],
            1,
            "this PR needs a MINOR bump",
            id="feat-needs-minor",
        ),
        pytest.param(
            "feat: add thing",
            "constk",
            "1.6.6",
            ["src/a.py"],
            ["v1.5.9"],
            0,
            "1.6.6 is ahead of release v1.5.9",
            id="feat-minor-ahead",
        ),
        pytest.param(
            # develop already bumped to 1.6.6 earlier this cycle.
            "fix: another thing",
            "constk",
            "1.6.6",
            ["src/a.py"],
            ["v1.6.5"],
            0,
            "ahead of release",
            id="second-pr-in-cycle",
        ),
        pytest.param(
            "feat: forgot to bump",
            "constk",
            "1.6.6",
            ["src/a.py"],
            ["v1.6.6"],
            1,
            "::error::pyproject version 1.6.6 is not ahead of the latest release",
            id="not-ahead",
        ),
        pytest.param(
            "chore: sneak a src edit",
            "constk",
            "1.6.6",
            ["src/api/x.py"],
            ["v1.6.6"],
            1,
            "touches runtime paths: src/api/x.py",
            id="runtime-path",
        ),
        pytest.param(
            "docs: fix readme",
            "constk",
            "1.6.6",
            ["README.md"],
            ["v1.6.6"],
            0,
            "Version bump not required",
            id="docs-only",
        ),
        pytest.param(
            "chore(deps): bump actions/x",
            "dependabot[bot]",
            "1.6.6",
            [".github/workflows/ci.yml"],
            ["v1.6.6"],
            0,
            "Dependabot PR",
            id="dependabot-exempt",
        ),
        pytest.param(
            "feat: first feature",
            "constk",
            "1.6.5",
            ["src/a.py"],
            [],
            0,
            "Version bumped: 1.6.5 -> 1.6.6",
            id="no-tags-bumped",
        ),
        pytest.param(
            "feat: first feature",
            "constk",
            "1.6.6",
            ["src/a.py"],
            [],
            1,
            "unchanged from develop",
            id="no-tags-unchanged",
        ),
    ],
)
def test_main_bump_policy(
    fake_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    title: str,
    author: str,
    base: str,
    files: list[str],
    tags: list[str],
    rc: int,
    expected: str,
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    set_event_payload(monkeypatch, fake_repo, title, author=author)
    stub_git(monkeypatch, pyproject_text(base), files=files, tags=tags)

    assert cvb.main() == rc
    assert expected in capsys.readouterr().out


def test_main_dependency_change_without_bump_fails(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (fake_repo / "pyproject.toml").write_text(
        pyproject_text("1.6.6", 'dependencies = ["fastapi", "httpx"]\n'),
        encoding="utf-8",
    )
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    set_event_payload(monkeypatch, fake_repo, "chore: add httpx")
    stub_git(
        monkeypatch,
        pyproject_text("1.6.6", 'dependencies = ["fastapi"]\n'),
        files=["pyproject.toml"],
        tags=["v1.6.6"],
    )

    assert cvb.main() == 1
    assert "[project] table" in capsys.readouterr().out


def test_main_dependabot_with_stale_lock_still_fails(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (fake_repo / "uv.lock").write_text(
        '[[package]]\nname = "harness-python-react"\nversion = "1.6.5"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    set_event_payload(
        monkeypatch, fake_repo, "chore(deps): bump x", author="dependabot[bot]"
    )
    stub_git(
        monkeypatch, pyproject_text("1.6.6"), files=[".github/a.yml"], tags=["v1.6.6"]
    )

    assert cvb.main() == 1
    assert "self-version disagree" in capsys.readouterr().out
