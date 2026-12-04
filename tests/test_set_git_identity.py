"""Tests for .claude/hooks/set_git_identity.py author remapping."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "set_git_identity.py"
_git = shutil.which("git")
if _git is None:
    raise RuntimeError("git executable required for identity tests")
GIT: str = _git


def _load_module() -> object:
    spec = importlib.util.spec_from_file_location("set_git_identity", HOOK)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def identity_mod() -> object:
    return _load_module()


def test_read_primary_author_from_repo_pyproject(identity_mod: object) -> None:
    root = Path(__file__).resolve().parents[1]
    author = identity_mod.read_primary_author(root / "pyproject.toml")  # type: ignore[attr-defined]
    assert author is not None
    name, email = author
    assert "Constantinos" in name
    assert email.endswith("@users.noreply.github.com")
    assert "constk" in email


def test_read_primary_author_missing_file(identity_mod: object, tmp_path: Path) -> None:
    assert identity_mod.read_primary_author(tmp_path / "nope.toml") is None  # type: ignore[attr-defined]


def test_read_primary_author_requires_name_and_email(
    identity_mod: object, tmp_path: Path
) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        '[project]\nname = "x"\nauthors = [{ name = "Only Name" }]\n',
        encoding="utf-8",
    )
    assert identity_mod.read_primary_author(pyproject) is None  # type: ignore[attr-defined]


def test_apply_local_git_identity(identity_mod: object, tmp_path: Path) -> None:
    subprocess.check_call(  # noqa: S603 - fixed git binary from PATH
        [GIT, "init"], cwd=tmp_path, stdout=subprocess.DEVNULL
    )
    ok = identity_mod.apply_local_git_identity(  # type: ignore[attr-defined]
        tmp_path, "Test Maintainer", "test@users.noreply.github.com"
    )
    assert ok is True
    name = subprocess.check_output(  # noqa: S603 - fixed git binary from PATH
        [GIT, "config", "--local", "--get", "user.name"],
        cwd=tmp_path,
        text=True,
    ).strip()
    email = subprocess.check_output(  # noqa: S603 - fixed git binary from PATH
        [GIT, "config", "--local", "--get", "user.email"],
        cwd=tmp_path,
        text=True,
    ).strip()
    assert name == "Test Maintainer"
    assert email == "test@users.noreply.github.com"


def test_configure_from_pyproject_end_to_end(
    identity_mod: object, tmp_path: Path
) -> None:
    subprocess.check_call(  # noqa: S603 - fixed git binary from PATH
        [GIT, "init"], cwd=tmp_path, stdout=subprocess.DEVNULL
    )
    (tmp_path / "pyproject.toml").write_text(
        "[project]\n"
        'name = "demo"\n'
        "authors = [\n"
        '  { name = "Ada Lovelace", email = "ada@users.noreply.github.com" },\n'
        "]\n",
        encoding="utf-8",
    )
    applied = identity_mod.configure_from_pyproject(tmp_path)  # type: ignore[attr-defined]
    assert applied == ("Ada Lovelace", "ada@users.noreply.github.com")
