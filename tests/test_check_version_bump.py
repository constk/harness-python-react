"""Tests for `.github/scripts/check_version_bump.py`.

Covers the parsing helpers and end-to-end `main()` behaviour by stubbing
the `git show` subprocess call and the GitHub Actions event payload.
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / ".github" / "scripts" / "check_version_bump.py"


def _load_script() -> Any:
    """Load the check_version_bump module by file path (it lives outside src/)."""
    spec = importlib.util.spec_from_file_location("check_version_bump", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        msg = f"Could not load script at {SCRIPT_PATH}"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cvb = _load_script()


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
    assert cvb.is_release_pr(title) is expected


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
    assert cvb.commit_type(title) == expected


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
    assert cvb.parse_semver(text) == expected


def test_latest_release_orders_numerically() -> None:
    assert cvb.latest_release(["v0.2.29", "v0.10.0", "v0.3.6", "vnext"]) == (0, 10, 0)


def test_latest_release_none_without_semver_tags() -> None:
    assert cvb.latest_release(["vnext", "build-1"]) is None


# ---------- project_table_changed ----------


def test_project_table_ignores_version_only_change() -> None:
    base = '[project]\nname = "x"\nversion = "1.0.0"\ndependencies = ["a"]\n'
    head = '[project]\nname = "x"\nversion = "1.0.1"\ndependencies = ["a"]\n'
    assert cvb.project_table_changed(base, head) is False


def test_project_table_detects_dependency_change() -> None:
    base = '[project]\nname = "x"\nversion = "1.0.0"\ndependencies = ["a"]\n'
    head = '[project]\nname = "x"\nversion = "1.0.0"\ndependencies = ["a", "b"]\n'
    assert cvb.project_table_changed(base, head) is True


def test_project_table_ignores_tool_config() -> None:
    base = '[project]\nname = "x"\n\n[tool.ruff]\nline-length = 88\n'
    head = '[project]\nname = "x"\n\n[tool.ruff]\nline-length = 100\n'
    assert cvb.project_table_changed(base, head) is False


# ---------- bump_requirement ----------


@pytest.mark.parametrize(
    "title,author,files,project_changed,required",
    [
        ("chore(deps): bump x", "dependabot[bot]", ["src/a.py"], False, False),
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
    got, reason = cvb.bump_requirement(
        title, author, files, project_changed=project_changed
    )
    assert got is required
    assert reason


# ---------- main() end-to-end ----------


def _pyproject(version: str, deps: str = "") -> str:
    return f'[project]\nname = "harness-python-react"\nversion = "{version}"\n{deps}'


@pytest.fixture
def fake_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Set up a fake repo root with pyproject.toml + uv.lock and chdir into it."""
    (tmp_path / "pyproject.toml").write_text(_pyproject("1.6.6"), encoding="utf-8")
    (tmp_path / "uv.lock").write_text(
        '[[package]]\nname = "harness-python-react"\nversion = "1.6.6"\n'
        'source = { editable = "." }\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    yield tmp_path


def _set_event_payload(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    title: str,
    author: str = "constk",
) -> None:
    event_file = tmp_path / "event.json"
    event_file.write_text(
        json.dumps({"pull_request": {"title": title, "user": {"login": author}}}),
        encoding="utf-8",
    )
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_file))


def _stub_git(
    monkeypatch: pytest.MonkeyPatch,
    base_pyproject: str,
    *,
    files: list[str] | None = None,
    tags: list[str] | None = None,
) -> None:
    def fake_show(path: Path, base_ref: str) -> str:
        assert str(path) == "pyproject.toml"
        assert base_ref == "develop"
        return base_pyproject

    monkeypatch.setattr(cvb, "git_show_at_base", fake_show)
    monkeypatch.setattr(cvb, "changed_files", lambda _base: list(files or []))
    monkeypatch.setattr(cvb, "release_tags", lambda: list(tags or []))


def test_main_ahead_of_release_passes(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, fake_repo, "feat: add thing")
    _stub_git(monkeypatch, _pyproject("1.6.5"), files=["src/a.py"], tags=["v1.6.5"])

    assert cvb.main() == 0
    assert "1.6.6 is ahead of release v1.6.5" in capsys.readouterr().out


def test_main_second_pr_in_cycle_needs_no_new_bump(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # develop is already at 1.6.6 (bumped earlier this cycle); last release 1.6.5.
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, fake_repo, "fix: another thing")
    _stub_git(monkeypatch, _pyproject("1.6.6"), files=["src/a.py"], tags=["v1.6.5"])

    assert cvb.main() == 0
    assert "ahead of release" in capsys.readouterr().out


def test_main_not_ahead_of_release_fails(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, fake_repo, "feat: forgot to bump")
    _stub_git(monkeypatch, _pyproject("1.6.6"), files=["src/a.py"], tags=["v1.6.6"])

    assert cvb.main() == 1
    out = capsys.readouterr().out
    assert "::error::" in out
    assert "not ahead of the latest release v1.6.6" in out


def test_main_runtime_path_without_bump_fails(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, fake_repo, "chore: sneak a src edit")
    _stub_git(monkeypatch, _pyproject("1.6.6"), files=["src/api/x.py"], tags=["v1.6.6"])

    assert cvb.main() == 1
    assert "touches runtime paths: src/api/x.py" in capsys.readouterr().out


def test_main_docs_only_needs_no_bump(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, fake_repo, "docs: fix readme")
    _stub_git(monkeypatch, _pyproject("1.6.6"), files=["README.md"], tags=["v1.6.6"])

    assert cvb.main() == 0
    assert "Version bump not required" in capsys.readouterr().out


def test_main_dependency_change_without_bump_fails(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (fake_repo / "pyproject.toml").write_text(
        _pyproject("1.6.6", 'dependencies = ["fastapi", "httpx"]\n'), encoding="utf-8"
    )
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, fake_repo, "chore: add httpx")
    _stub_git(
        monkeypatch,
        _pyproject("1.6.6", 'dependencies = ["fastapi"]\n'),
        files=["pyproject.toml"],
        tags=["v1.6.6"],
    )

    assert cvb.main() == 1
    assert "[project] table" in capsys.readouterr().out


def test_main_dependabot_exempt(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(
        monkeypatch, fake_repo, "chore(deps): bump actions/x", author="dependabot[bot]"
    )
    _stub_git(
        monkeypatch,
        _pyproject("1.6.6"),
        files=[".github/workflows/ci.yml"],
        tags=["v1.6.6"],
    )

    assert cvb.main() == 0
    assert "Dependabot PR" in capsys.readouterr().out


def test_main_dependabot_with_stale_lock_still_fails(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (fake_repo / "uv.lock").write_text(
        '[[package]]\nname = "harness-python-react"\nversion = "1.6.5"\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(
        monkeypatch, fake_repo, "chore(deps): bump x", author="dependabot[bot]"
    )
    _stub_git(monkeypatch, _pyproject("1.6.6"), files=["uv.lock"], tags=["v1.6.6"])

    assert cvb.main() == 1
    assert "self-version disagree" in capsys.readouterr().out


def test_main_no_tags_falls_back_to_base(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, fake_repo, "feat: first feature")
    _stub_git(monkeypatch, _pyproject("1.6.5"), files=["src/a.py"], tags=[])

    assert cvb.main() == 0
    assert "Version bumped: 1.6.5 -> 1.6.6" in capsys.readouterr().out


def test_main_no_tags_unchanged_fails(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, fake_repo, "feat: first feature")
    _stub_git(monkeypatch, _pyproject("1.6.6"), files=["src/a.py"], tags=[])

    assert cvb.main() == 1
    assert "unchanged from develop" in capsys.readouterr().out


def test_main_malformed_event_treated_as_untyped(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    event_file = fake_repo / "event.json"
    event_file.write_text("{not json", encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_file))
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _stub_git(monkeypatch, _pyproject("1.6.6"), files=["src/a.py"], tags=["v1.6.6"])

    assert cvb.main() == 1
    assert "touches runtime paths" in capsys.readouterr().out


def test_main_git_failure_exits_2(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, fake_repo, "feat: x")
    _stub_git(monkeypatch, _pyproject("1.6.5"), files=["src/a.py"])

    def boom() -> list[str]:
        msg = "git tag --list failed: nope"
        raise RuntimeError(msg)

    monkeypatch.setattr(cvb, "release_tags", boom)
    assert cvb.main() == 2
    assert "git tag --list failed" in capsys.readouterr().out


def test_main_release_prefix_exempt(
    fake_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GITHUB_BASE_REF", "main")
    _set_event_payload(monkeypatch, fake_repo, "release: v1.6.6 — harness")

    def no_git(*_args: object) -> object:
        msg = "release: PRs must not consult git"
        raise AssertionError(msg)

    monkeypatch.setattr(cvb, "git_show_at_base", no_git)
    monkeypatch.setattr(cvb, "changed_files", no_git)
    monkeypatch.setattr(cvb, "release_tags", no_git)

    assert cvb.main() == 0
    assert "release: PR" in capsys.readouterr().out


def test_main_uv_lock_mismatch_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "harness-python-react"\nversion = "1.6.6"\n',
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").write_text(
        '[[package]]\nname = "harness-python-react"\nversion = "1.6.5"\n'  # stale!
        'source = { editable = "." }\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, tmp_path, "feat: stale lock")
    _stub_git(monkeypatch, _pyproject("1.6.5"), files=["src/a.py"], tags=["v1.6.5"])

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
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "harness-python-react"\n# version missing\n',
        encoding="utf-8",
    )
    (tmp_path / "uv.lock").write_text(
        '[[package]]\nname = "harness-python-react"\nversion = "1.6.6"\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_BASE_REF", "develop")
    _set_event_payload(monkeypatch, tmp_path, "feat: x")
    _stub_git(monkeypatch, _pyproject("1.6.5"), files=["src/a.py"], tags=["v1.6.5"])

    assert cvb.main() == 2
    assert "::error::" in capsys.readouterr().out


# Ensure the loader didn't accidentally leave os.environ polluted.
def test_environ_unaffected_by_loader() -> None:
    # Sanity: nothing the script does at import time touches os.environ.
    assert "CHECK_VERSION_BUMP_LOADED" not in os.environ
