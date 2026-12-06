"""Pure decision rules for `check_version_bump.py`.

Kept separate from the git / file I/O in `check_version_bump.py` so the
policy (which PRs need a bump, how versions compare) reads and tests on its
own. See `docs/DEVELOPMENT.md#version-bump-policy`.
"""

from __future__ import annotations

import re
import tomllib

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
