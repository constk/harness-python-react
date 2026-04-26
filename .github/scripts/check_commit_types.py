#!/usr/bin/env python3
"""Verify the commit-type allowlist stays in sync across two configs.

Seven prefixes are allowed on commits and PR titles: feat, fix, docs,
test, refactor, chore, release. Two places enforce that list today:

1. ``[tool.commitizen].customize.schema_pattern`` in ``pyproject.toml`` —
   the commitizen regex (commit-msg hook, local).
2. ``.github/workflows/pr-title.yml`` ``types:`` input to the
   ``amannn/action-semantic-pull-request`` step — the PR-title CI check.

Both are hand-maintained. Add a type in one, forget the other, and the
two layers drift: commits fail locally but PR titles pass (or vice
versa). ``docs/DEVELOPMENT.md`` explicitly warns these must stay in
sync, but prose warnings drift too.

This script mirrors the ``check_required_contexts.py`` pattern from #72
for this second drift class. Fails CI when the two sets disagree in
either direction.

Usage (from repo root):

    uv run python .github/scripts/check_commit_types.py
"""

from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

import yaml

PYPROJECT = Path("pyproject.toml")
PR_TITLE_YML = Path(".github/workflows/pr-title.yml")

# Matches the first alternation group in the commitizen schema_pattern.
# Schema example: ^(feat|fix|rc2|hot-fix|...)(\([\w\-]+\))?!?:\s.+
# Captures: feat|fix|rc2|hot-fix|...
#
# Character class [a-z0-9\-|]+ allows:
#   - lowercase letters (standard types: feat, fix, docs, ...)
#   - digits (release-candidate patterns: rc2, v2, ...)
#   - hyphens (compound types: hot-fix, post-release, ...)
#   - the `|` separator
# Widened from [a-z|]+ (#91): the tighter class would silently truncate
# extraction when a future type contained digits or hyphens.
_SCHEMA_ALTERNATION_RE = re.compile(r"\^\(([a-z0-9\-|]+)\)")


def commitizen_types() -> set[str]:
    """Return the set of types allowed by the commitizen schema regex."""
    data = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    schema: str = (
        data.get("tool", {})
        .get("commitizen", {})
        .get("customize", {})
        .get("schema_pattern", "")
    )
    if not schema:
        msg = "[tool.commitizen].customize.schema_pattern not found in pyproject.toml"
        raise ValueError(msg)
    match = _SCHEMA_ALTERNATION_RE.search(schema)
    if not match:
        msg = (
            "Could not extract the type alternation group from "
            f"schema_pattern: {schema!r}. Expected it to start with "
            "'^(<type>|<type>|...)'."
        )
        raise ValueError(msg)
    types = {t for t in match.group(1).split("|") if t}
    # Defensive: a malformed pattern like "^(|feat)..." could produce an
    # empty type after split. If nothing survives the filter, raise rather
    # than return a silent-pass empty set that would trivially match an
    # empty set from the other extractor (#92).
    if not types:
        msg = (
            "Empty type alternation extracted from schema_pattern. "
            f"Check pyproject.toml: {schema!r}"
        )
        raise ValueError(msg)
    return types


def pr_title_types() -> set[str]:
    """Return the set of types declared in the pr-title workflow."""
    data = yaml.safe_load(PR_TITLE_YML.read_text(encoding="utf-8"))
    for job in data.get("jobs", {}).values():
        for step in job.get("steps", []):
            uses = step.get("uses", "")
            if "action-semantic-pull-request" in uses:
                types_block: str = step.get("with", {}).get("types", "")
                types = {
                    line.strip() for line in types_block.splitlines() if line.strip()
                }
                # An empty or whitespace-only `types:` block would return an
                # empty set and trivially match an empty commitizen set —
                # masking a real config error. Fail loudly instead (#92).
                if not types:
                    msg = (
                        f"`types:` block in {PR_TITLE_YML} is empty or "
                        "whitespace-only. Expected at least one commit type "
                        "per line."
                    )
                    raise ValueError(msg)
                return types
    msg = (
        "Could not find an `amannn/action-semantic-pull-request` step in "
        f"{PR_TITLE_YML}. If the action was renamed or the file moved, "
        "update this script."
    )
    raise ValueError(msg)


def main() -> int:
    cz = commitizen_types()
    pr = pr_title_types()

    # Belt-and-braces safety net: both extractors raise on empty, but guard
    # against a future refactor that drops the raise (#92).
    if not cz or not pr:
        print(
            "::error::One or both extractors returned empty; sync check cannot "
            "proceed. commitizen_types() empty: "
            f"{not cz}; pr_title_types() empty: {not pr}."
        )
        return 1

    if cz == pr:
        print(f"Commit types in sync ({len(cz)} types): {sorted(cz)}")
        return 0

    print(
        "::error::[tool.commitizen].customize.schema_pattern and "
        ".github/workflows/pr-title.yml types are out of sync"
    )
    for name in sorted(cz - pr):
        print(f"::error::  + in commitizen only: {name!r}")
    for name in sorted(pr - cz):
        print(f"::error::  - in pr-title.yml only: {name!r}")
    print(
        "\nFix: update both the schema_pattern in pyproject.toml AND "
        "the `types` list in .github/workflows/pr-title.yml so they "
        "contain the same type names. See docs/DEVELOPMENT.md#commit-messages "
        "for the current allowed list."
    )
    return 1


if __name__ == "__main__":
    sys.exit(main())
