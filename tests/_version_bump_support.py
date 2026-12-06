"""Shared loader + stubs for the `check_version_bump.py` test files."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / ".github" / "scripts"
SCRIPT_PATH = SCRIPTS_DIR / "check_version_bump.py"


def _load_script() -> Any:
    """Load the check_version_bump module by file path (it lives outside src/)."""
    spec = importlib.util.spec_from_file_location("check_version_bump", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        msg = f"Could not load script at {SCRIPT_PATH}"
        raise RuntimeError(msg)
    # CI runs the script directly, so its sibling `version_bump_policy`
    # resolves from the script's own directory; mirror that here.
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cvb = _load_script()
# The sibling import inside check_version_bump registered the policy module.
vbp = sys.modules["version_bump_policy"]


def pyproject_text(version: str, deps: str = "") -> str:
    return f'[project]\nname = "harness-python-react"\nversion = "{version}"\n{deps}'


def write_repo(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    pyproject: str | None = None,
    lock_version: str = "1.6.6",
) -> Path:
    """Write pyproject.toml + uv.lock under `root` and chdir into it."""
    (root / "pyproject.toml").write_text(
        pyproject_text("1.6.6") if pyproject is None else pyproject,
        encoding="utf-8",
    )
    (root / "uv.lock").write_text(
        '[[package]]\nname = "harness-python-react"\n'
        f'version = "{lock_version}"\nsource = {{ editable = "." }}\n',
        encoding="utf-8",
    )
    monkeypatch.chdir(root)
    return root


def set_event_payload(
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


def stub_git(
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
