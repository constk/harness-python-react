#!/usr/bin/env python3
"""SessionStart hook — inject branch/status + remap git author identity.

Claude Code treats stdout as `additionalContext` on SessionStart, so this script
prints the current git branch and `git status --short` — giving the agent the
same orientation a human gets from opening the terminal. It also remaps
repo-local ``user.name`` / ``user.email`` from ``pyproject.toml`` authors so
Cloud/Claude agent commits do not land as ``cursoragent@cursor.com``.

Silent and zero-exit on any failure: a missing git directory or a transient
command error must never block session startup.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def project_dir() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent.parent.parent


def git_output(args: list[str], cwd: Path) -> str:
    try:
        return subprocess.check_output(
            ["git", *args],
            cwd=cwd,
            stderr=subprocess.DEVNULL,
            text=True,
            errors="replace",
            timeout=5,
        ).strip()
    except (
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        FileNotFoundError,
    ):
        return ""


def apply_maintainer_git_identity(base: Path) -> str | None:
    """Run set_git_identity.py; return ``name <email>`` when applied."""
    script = Path(__file__).resolve().parent / "set_git_identity.py"
    try:
        completed = subprocess.run(
            [sys.executable, str(script)],
            cwd=base,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=10,
            check=False,
            env={**os.environ, "CLAUDE_PROJECT_DIR": str(base)},
        )
    except OSError, subprocess.TimeoutExpired:
        return None
    if completed.returncode != 0:
        return None
    name = git_output(["config", "--local", "--get", "user.name"], base)
    email = git_output(["config", "--local", "--get", "user.email"], base)
    if name and email:
        return f"{name} <{email}>"
    return None


def main() -> None:
    base = project_dir()
    identity = apply_maintainer_git_identity(base)
    branch = git_output(["branch", "--show-current"], base)
    status = git_output(["status", "--short"], base)

    if not branch and not status and identity is None:
        return

    lines = ["# Repository context (injected by SessionStart hook)"]
    if identity is not None:
        lines.append(f"- Git author (local): `{identity}` (from pyproject authors)")
    if branch:
        lines.append(f"- Current branch: `{branch}`")
    if status:
        lines.append("")
        lines.append("Working tree (`git status --short`):")
        lines.append("```")
        lines.append(status)
        lines.append("```")
    else:
        lines.append("- Working tree: clean")

    sys.stdout.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
