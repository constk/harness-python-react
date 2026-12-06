"""Error and exit-code paths of `.github/scripts/check_version_bump.py`.

Sibling to `test_check_version_bump.py`, which covers the bump policy.
"""

from __future__ import annotations

import os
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


@pytest.fixture
def fake_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return write_repo(tmp_path, monkeypatch)


def test_main_malformed_event_treated_as_untyped(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    event_file = fake_repo / "event.json"
    event_file.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_file))
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    stub_git(monkeypatch, pyproject_text("1.6.6"), files=["src/a.py"], tags=["v1.6.6"])

    assert cvb.main() == 1
    assert "touches runtime paths" in capsys.readouterr().out


def test_main_git_failure_exits_2(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    set_event_payload(monkeypatch, fake_repo, "feat: x")
    stub_git(monkeypatch, pyproject_text("1.6.5"), files=["src/a.py"])

    def boom() -> list[str]:
        msg = "git tag --list failed: nope"
        raise RuntimeError(msg)

    monkeypatch.setattr(cvb, "release_tags", boom)
    assert cvb.main() == 2
    assert "git tag --list failed" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("tags", "rc"),
    [(["v1.6.5"], 0), ([], 0), (["v1.6.6"], 1)],
    ids=["ahead-of-tag", "no-tags", "tag-already-exists"],
)
def test_main_release_pr_needs_only_a_new_tag(
    fake_repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tags: list[str],
    rc: int,
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "main")
    set_event_payload(monkeypatch, fake_repo, "release: v1.6.6 — harness")

    def no_diff(*_args: object) -> object:
        msg = "release: PRs must not consult the base diff"
        raise AssertionError(msg)

    monkeypatch.setattr(cvb, "git_show_at_base", no_diff)
    monkeypatch.setattr(cvb, "changed_files", no_diff)
    monkeypatch.setattr(cvb, "release_tags", lambda: tags)

    assert cvb.main() == rc
    out = capsys.readouterr().out
    assert "release: PR" in out
    assert ("the tag exists" in out) is (rc == 1)


def test_changed_files_reads_nul_separated_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_output(args: list[str], **_kw: object) -> str:
        calls.append(args)
        return "src/caf\u00e9.py\0README.md\0"

    monkeypatch.setattr(cvb.subprocess, "check_output", fake_output)
    assert cvb.changed_files("develop") == ["src/caf\u00e9.py", "README.md"]
    assert "-z" in calls[0]
    assert "--no-renames" in calls[0]


@pytest.mark.parametrize("version", ["0.4.0rc1", "1.6.6.post1"])
def test_main_non_plain_head_version_exits_2(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    version: str,
) -> None:
    write_repo(
        tmp_path,
        monkeypatch,
        pyproject=pyproject_text(version),
        lock_version=version,
    )
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    set_event_payload(monkeypatch, tmp_path, "fix: x")
    stub_git(monkeypatch, pyproject_text("1.6.5"), files=["src/a.py"], tags=["v1.6.5"])

    assert cvb.main() == 2
    assert "is not plain X.Y.Z" in capsys.readouterr().out


def test_main_uv_lock_mismatch_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write_repo(tmp_path, monkeypatch, lock_version="1.6.5")  # stale lock
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    set_event_payload(monkeypatch, tmp_path, "feat: stale lock")
    stub_git(monkeypatch, pyproject_text("1.6.5"), files=["src/a.py"], tags=["v1.6.5"])

    assert cvb.main() == 1
    err = capsys.readouterr().out
    assert "self-version disagree" in err


def test_main_no_base_ref_skips(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Outside a PR run there is no GITHUB_BASE_REF; the gate degrades green.
    monkeypatch.delenv("GITHUB_BASE_REF", raising=False)
    monkeypatch.delenv("GITHUB_EVENT_PATH", raising=False)
    assert cvb.main() == 0
    assert "skipping" in capsys.readouterr().out


def test_main_parse_error_exits_2(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    write_repo(
        tmp_path,
        monkeypatch,
        pyproject='[project]\nname = "harness-python-react"\n# version missing\n',
    )
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    set_event_payload(monkeypatch, tmp_path, "feat: x")
    stub_git(monkeypatch, pyproject_text("1.6.5"), files=["src/a.py"], tags=["v1.6.5"])

    assert cvb.main() == 2
    assert "::error::" in capsys.readouterr().out


# Ensure the loader didn't accidentally leave os.environ polluted.
def test_environ_unaffected_by_loader() -> None:
    # Sanity: nothing the script does at import time touches os.environ.
    assert "CHECK_VERSION_BUMP_LOADED" not in os.environ
