#!/usr/bin/env python3
"""Verify the project version is ahead of the last release when it must be.

Per `docs/DEVELOPMENT.md`, the version moves once per release cycle, not
once per PR. A PR *requires* a bump only when it changes what ships:

- its title type is `feat`, `fix`, or `refactor`; or
- it touches runtime paths (`src/`, `frontend/src/`, `Dockerfile`,
  `uv.lock`, `frontend/package*.json`); or
- it changes the `[project]` table of `pyproject.toml` (other than
  `version`) — dependencies, `requires-python`, entry points.

"Bumped" means `[project] version` is strictly greater than the newest
`vX.Y.Z` release tag. Once one PR in a cycle has bumped (usually the
post-release rollup), later PRs in the same cycle pass without bumping
again. Without a release tag, the comparison falls back to the base branch.

Exempt from the bump requirement: `release:` PRs (the dev version IS the
release version) and Dependabot PRs (Dependabot cannot hand-edit
`pyproject.toml` + `uv.lock`).

Always enforced, exempt or not: `uv.lock`'s `[[package]] name =
"harness-python-react"` block shows the same version as `pyproject.toml`.
Hand-edit the lockfile to avoid silent transitive-dep upgrades that
`uv lock` would pull in.

Usage (CI, on pull_request events; needs full history + tags):

    python .github/scripts/check_version_bump.py

Required env (set by GitHub Actions on `pull_request`):

- `GITHUB_BASE_REF`   — base branch name (e.g. "develop")
- `GITHUB_EVENT_PATH` — path to event JSON (PR title + author)

Exit codes:
  0 — bump not required, or version ahead of the last release
  1 — bump required but missing, or pyproject + uv.lock disagree
  2 — script-level error (missing env, parse failure)
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

PYPROJECT = Path("pyproject.toml")
UV_LOCK = Path("uv.lock")
PACKAGE_NAME = "harness-python-react"
EVENT_READ_ERRORS = (OSError, json.JSONDecodeError)

DEPENDABOT_LOGIN = "dependabot[bot]"
BUMP_REQUIRED_TYPES = frozenset({"feat", "fix", "refactor"})
RUNTIME_DIRS = ("src", "frontend/src")
RUNTIME_FILES = frozenset(
    {
        "Dockerfile",
        "uv.lock",
        "frontend/package.json",
        "frontend/package-lock.json",
    }
)
_SEMVER_TAG_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")

# Match the project's self-version block in uv.lock:
#
#     [[package]]
#     name = "harness-python-react"
#     version = "0.1.0"
#
# Tolerant of whitespace variation across uv versions.
_LOCK_BLOCK_RE = re.compile(
    r"\[\[package\]\]\s*\n"
    rf'name\s*=\s*"{re.escape(PACKAGE_NAME)}"\s*\n'
    r'version\s*=\s*"([^"]+)"',
)


def pyproject_version(toml_text: str) -> str:
    """Extract `[project] version` from a pyproject.toml string."""
    data = tomllib.loads(toml_text)
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not version:
        msg = "[project] version not found in pyproject.toml"
        raise ValueError(msg)
    return version


def uv_lock_self_version(lock_text: str) -> str:
    """Extract the project self-version from a uv.lock string."""
    match = _LOCK_BLOCK_RE.search(lock_text)
    if not match:
        msg = (
            f'Could not find [[package]] name = "{PACKAGE_NAME}" block in '
            "uv.lock. Has the project name changed?"
        )
        raise ValueError(msg)
    return match.group(1)


def git_show_at_base(path: Path, base_ref: str) -> str:
    """Read a tracked file's content at `origin/<base_ref>` via git.

    `base_ref` is sourced from `GITHUB_BASE_REF` which GitHub Actions sets to
    a validated branch name; `path` is a static `Path` constant in this module.
    Neither is user input, so the bandit S603/S607 warnings on the subprocess
    call are suppressed.
    """
    try:
        return subprocess.check_output(  # noqa: S603 - args are CI-trusted
            ["git", "show", f"origin/{base_ref}:{path}"],  # noqa: S607 - git on PATH
            text=True,
            stderr=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as e:
        msg = (
            f"git show origin/{base_ref}:{path} failed: "
            f"{e.stderr.strip() or e.returncode}"
        )
        raise RuntimeError(msg) from e


def changed_files(base_ref: str) -> list[str]:
    """Return paths changed between `origin/<base_ref>` and HEAD."""
    try:
        out = subprocess.check_output(  # noqa: S603 - args are CI-trusted
            [  # noqa: S607 - git on PATH
                "git",
                "diff",
                "--name-only",
                f"origin/{base_ref}...HEAD",
            ],
            text=True,
            stderr=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as e:
        msg = (
            f"git diff origin/{base_ref}...HEAD failed: "
            f"{e.stderr.strip() or e.returncode}"
        )
        raise RuntimeError(msg) from e
    return [line for line in out.splitlines() if line.strip()]


def release_tags() -> list[str]:
    """Return every tag name in the checkout (needs `fetch-depth: 0`)."""
    try:
        out = subprocess.check_output(
            ["git", "tag", "--list", "v*"],  # noqa: S607 - git on PATH
            text=True,
            stderr=subprocess.PIPE,
        )
    except subprocess.CalledProcessError as e:
        msg = f"git tag --list failed: {e.stderr.strip() or e.returncode}"
        raise RuntimeError(msg) from e
    return [line.strip() for line in out.splitlines() if line.strip()]


def _event_pull_request() -> dict[str, object] | None:
    event_path = os.environ.get("GITHUB_EVENT_PATH")
    if not event_path:
        return None
    try:
        data = json.loads(Path(event_path).read_text(encoding="utf-8"))
    except EVENT_READ_ERRORS:
        return None
    pr = data.get("pull_request") if isinstance(data, dict) else None
    return pr if isinstance(pr, dict) else None


def pr_title_from_event() -> str | None:
    """Read the PR title from the GitHub Actions event payload, if present."""
    pr = _event_pull_request()
    title = pr.get("title") if pr else None
    return title if isinstance(title, str) else None


def pr_author_from_event() -> str | None:
    """Read the PR author login from the GitHub Actions event payload."""
    pr = _event_pull_request()
    user = pr.get("user") if pr else None
    login = user.get("login") if isinstance(user, dict) else None
    return login if isinstance(login, str) else None


def is_release_pr(title: str | None) -> bool:
    """A `release:` PR is exempt from the bump requirement."""
    if not title:
        return False
    return title.lstrip().lower().startswith("release:")


def commit_type(title: str | None) -> str | None:
    """Conventional-commit type of a PR title: `fix(api)!: x` → `fix`."""
    if not title:
        return None
    match = re.match(r"\s*([A-Za-z]+)(?:\([^)]*\))?!?:", title)
    return match.group(1).lower() if match else None


def parse_semver(text: str) -> tuple[int, int, int] | None:
    """Parse `X.Y.Z` or `vX.Y.Z`; anything else (pre-releases too) → None."""
    match = _SEMVER_TAG_RE.match(text.strip())
    if not match:
        return None
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch)


def latest_release(tags: list[str]) -> tuple[int, int, int] | None:
    """Highest `vX.Y.Z` among `tags`, or None when there is none."""
    versions = [v for v in (parse_semver(t) for t in tags) if v is not None]
    return max(versions, default=None)


def project_table_changed(base_toml: str, head_toml: str) -> bool:
    """True when `[project]` differs between base and head, ignoring `version`."""
    base = dict(tomllib.loads(base_toml).get("project", {}))
    head = dict(tomllib.loads(head_toml).get("project", {}))
    base.pop("version", None)
    head.pop("version", None)
    return base != head


def _is_runtime_path(path: str) -> bool:
    if path in RUNTIME_FILES:
        return True
    return any(path == d or path.startswith(d + "/") for d in RUNTIME_DIRS)


def bump_requirement(
    title: str | None,
    author: str | None,
    files: list[str],
    *,
    project_changed: bool,
) -> tuple[bool, str]:
    """Decide whether this PR must carry a version ahead of the last release.

    Returns `(required, reason)`; `reason` is logged either way.
    """
    if author == DEPENDABOT_LOGIN:
        return False, f"Dependabot PR ({author}) — exempt"
    kind = commit_type(title)
    if kind in BUMP_REQUIRED_TYPES:
        return True, f"`{kind}:` PR changes what ships"
    runtime = sorted(f for f in files if _is_runtime_path(f))
    if runtime:
        return True, f"touches runtime paths: {', '.join(runtime[:5])}"
    if project_changed:
        return True, "changes the pyproject.toml [project] table"
    return False, f"`{kind or 'untyped'}:` PR with no runtime changes"


def version_is_ahead(
    head_pp: str,
    base_pp: str,
    base_ref: str,
    last: tuple[int, int, int] | None,
) -> bool:
    """Is `head_pp` ahead of the last release (or of base, with no tags)?"""
    head_v = parse_semver(head_pp)
    if last is not None and head_v is not None:
        last_s = ".".join(map(str, last))
        if head_v > last:
            print(f"Version {head_pp} is ahead of release v{last_s} OK")
            return True
        print(
            f"::error::pyproject version {head_pp} is not ahead of the latest "
            f"release v{last_s}. Bump [project] version (PATCH for "
            "fix/refactor, MINOR for feat) and the self-version line in "
            "uv.lock. One bump per release cycle — see "
            "docs/DEVELOPMENT.md#version-bump-policy."
        )
        return False
    if head_pp == base_pp:
        print(
            f"::error::pyproject version unchanged from {base_ref} ({head_pp}) "
            "and no vX.Y.Z release tag to compare against. Bump [project] "
            "version and the uv.lock self-version line."
        )
        return False
    print(f"Version bumped: {base_pp} -> {head_pp} OK")
    return True


def main() -> int:
    base_ref = os.environ.get("GITHUB_BASE_REF")
    if not base_ref:
        print("::warning::GITHUB_BASE_REF not set; skipping (not a PR run).")
        return 0

    title = pr_title_from_event()
    author = pr_author_from_event()

    try:
        head_text = PYPROJECT.read_text(encoding="utf-8")
        head_pp = pyproject_version(head_text)
        head_lock = uv_lock_self_version(UV_LOCK.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"::error::{e}")
        return 2

    print(f"HEAD pyproject version:    {head_pp}")
    print(f"HEAD uv.lock self-version: {head_lock}")
    failed = False

    if is_release_pr(title):
        print(f"release: PR — version bump not required ({title!r})")
    else:
        try:
            base_text = git_show_at_base(PYPROJECT, base_ref)
            base_pp = pyproject_version(base_text)
            required, reason = bump_requirement(
                title,
                author,
                changed_files(base_ref),
                project_changed=project_table_changed(base_text, head_text),
            )
            last = latest_release(release_tags())
        except (ValueError, RuntimeError) as e:
            print(f"::error::{e}")
            return 2

        if not required:
            print(f"Version bump not required: {reason}.")
        else:
            print(f"Version bump required: {reason}.")
            failed = not version_is_ahead(head_pp, base_pp, base_ref, last)

    if head_pp != head_lock:
        print(
            f"::error::pyproject ({head_pp}) and uv.lock ({head_lock}) "
            "self-version disagree. Hand-edit the uv.lock "
            f'[[package]] name = "{PACKAGE_NAME}" block to match pyproject.toml.'
        )
        failed = True
    else:
        print("pyproject + uv.lock self-version match OK")

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
