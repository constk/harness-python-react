#!/usr/bin/env python3
"""Remap local git author identity to the first pyproject.toml author.

Hosted Cursor Cloud Agents default to ``Cursor Agent <cursoragent@cursor.com>``.
Squash-merges re-author as the merger, but GitHub preserves
``Co-authored-by: Cursor Agent <…>`` from the PR commits — that trailer is what
puts cursoragent on the repository Contributors panel.

This helper sets *local* (repo) ``user.name`` / ``user.email`` from
``[project].authors[0]`` so new agent commits attribute to the maintainer.
Forks inherit the behaviour by updating pyproject authors.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path


def project_dir() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent.parent


def read_primary_author(pyproject: Path) -> tuple[str, str] | None:
    """Return ``(name, email)`` from the first ``[project].authors`` entry."""
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except OSError, tomllib.TOMLDecodeError:
        return None
    project = data.get("project")
    if not isinstance(project, dict):
        return None
    authors = project.get("authors")
    if not isinstance(authors, list) or not authors:
        return None
    first = authors[0]
    if not isinstance(first, dict):
        return None
    name = first.get("name")
    email = first.get("email")
    if not isinstance(name, str) or not name.strip():
        return None
    if not isinstance(email, str) or not email.strip():
        return None
    return name.strip(), email.strip()


def apply_local_git_identity(cwd: Path, name: str, email: str) -> bool:
    """Set repo-local user.name / user.email. Returns True on success."""
    try:
        subprocess.check_call(
            ["git", "config", "--local", "user.name", name],
            cwd=cwd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        subprocess.check_call(
            ["git", "config", "--local", "user.email", email],
            cwd=cwd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError, FileNotFoundError:
        return False
    return True


def configure_from_pyproject(base: Path | None = None) -> tuple[str, str] | None:
    """Read pyproject authors and apply local git identity. Returns applied pair."""
    root = base if base is not None else project_dir()
    author = read_primary_author(root / "pyproject.toml")
    if author is None:
        return None
    name, email = author
    if not apply_local_git_identity(root, name, email):
        return None
    return name, email


def main() -> int:
    applied = configure_from_pyproject()
    if applied is None:
        return 1
    name, email = applied
    sys.stdout.write(f"git identity → {name} <{email}>\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
