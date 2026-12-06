"""Decision rules for `check_version_bump.py`.

Kept separate from the git / file I/O in `check_version_bump.py` so the
policy (which PRs need a bump, how versions compare) reads and tests on its
own. Only `version_is_ahead` has a side effect: it prints the verdict as a
GitHub Actions log line. See `docs/DEVELOPMENT.md#version-bump-policy`.
"""

from __future__ import annotations

import re
import tomllib

DEPENDABOT_LOGIN = "dependabot[bot]"
BUMP_REQUIRED_TYPES = frozenset({"feat", "fix", "refactor"})
RUNTIME_DIRS = ("src", "frontend/src", "frontend/public")
RUNTIME_FILES = frozenset(
    {
        "uv.lock",
        "frontend/package.json",
        "frontend/package-lock.json",
        "frontend/index.html",
        "frontend/vite.config.ts",
    }
)
# Dependabot is exempt only while it stays inside CI config; a human commit
# that adds runtime changes to its branch falls back to the normal rules.
DEPENDABOT_EXEMPT_DIR = ".github/"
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
    if path in RUNTIME_FILES or path.rsplit("/", 1)[-1].startswith("Dockerfile"):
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
    if author == DEPENDABOT_LOGIN and all(
        f.startswith(DEPENDABOT_EXEMPT_DIR) for f in files
    ):
        return False, f"Dependabot PR ({author}) touching only .github/ — exempt"
    kind = commit_type(title)
    if kind in BUMP_REQUIRED_TYPES:
        return True, f"`{kind}:` PR changes what ships"
    runtime = sorted(f for f in files if _is_runtime_path(f))
    if runtime:
        return True, f"touches runtime paths: {', '.join(runtime[:5])}"
    if project_changed:
        return True, "changes the pyproject.toml [project] table"
    return False, f"`{kind or 'untyped'}:` PR with no runtime changes"


def is_ahead(
    head: tuple[int, int, int], last: tuple[int, int, int], *, minor: bool
) -> bool:
    """`head` > `last`; with `minor`, the MAJOR.MINOR pair must move (a `feat`)."""
    return head[:2] > last[:2] if minor else head > last


def version_is_ahead(
    head_pp: str,
    base_pp: str,
    base_ref: str,
    last: tuple[int, int, int] | None,
    *,
    minor: bool = False,
) -> bool:
    """Is `head_pp` ahead of the last release (or of base, with no tags)?

    With `minor` (a `feat:` PR), MAJOR.MINOR must move past the release.
    """
    head_v = parse_semver(head_pp)
    if last is not None and head_v is not None:
        last_s = ".".join(map(str, last))
        if is_ahead(head_v, last, minor=minor):
            print(f"Version {head_pp} is ahead of release v{last_s} OK")
            return True
        need = "a MINOR bump" if minor else "a bump"
        print(
            f"::error::pyproject version {head_pp} is not ahead of the latest "
            f"release v{last_s} (this PR needs {need}). Bump [project] version "
            "(PATCH for fix/refactor, MINOR for feat) and the self-version "
            "line in uv.lock. One bump per release cycle — see "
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
