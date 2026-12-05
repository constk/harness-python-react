#!/usr/bin/env python3
"""Extract one Keep-a-Changelog version section for release-note prepend.

Writes the ``## [<version>] - <date>`` heading through (but not including)
the next ``## [`` heading, suitable as ``body_path`` for
softprops/action-gh-release (prepended ahead of GitHub-native notes).

Usage:

    python .github/scripts/extract_changelog_section.py \\
        --version 0.2.29 --changelog CHANGELOG.md --output release-notes.md

Exit codes:
  0 — section written
  1 — version section missing / empty
  2 — IO error
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path


def extract_section(text: str, version: str) -> str | None:
    """Return the markdown section for ``version``, or None if absent."""
    heading = re.compile(
        rf"^## \[{re.escape(version)}\]\s+-\s+\d{{4}}-\d{{2}}-\d{{2}}\s*$",
        re.MULTILINE,
    )
    match = heading.search(text)
    if match is None:
        return None
    start = match.start()
    rest = text[match.end() :]
    # Stop at the next Keep-a-Changelog heading OR the footer link block
    # (`[0.2.25]: https://…`) so a last/only version section does not
    # swallow compare links.
    boundary = re.search(r"^## \[|^\[.+\]:\s+\S+", rest, re.MULTILINE)
    end = match.end() + boundary.start() if boundary else len(text)
    section = text[start:end].strip()
    return section if section else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--version",
        required=True,
        help="Semver without v, e.g. 0.2.29",
    )
    parser.add_argument(
        "--changelog",
        type=Path,
        default=Path("CHANGELOG.md"),
        help="Path to CHANGELOG.md",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("release-notes.md"),
        help="Where to write the extracted section",
    )
    args = parser.parse_args(argv)

    try:
        text = args.changelog.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"::error::failed to read {args.changelog}: {exc}", file=sys.stderr)
        return 2

    section = extract_section(text, args.version)
    if section is None:
        print(
            f"::error::no ## [{args.version}] - YYYY-MM-DD section in {args.changelog}",
            file=sys.stderr,
        )
        return 1

    try:
        args.output.write_text(section + "\n", encoding="utf-8")
    except OSError as exc:
        print(f"::error::failed to write {args.output}: {exc}", file=sys.stderr)
        return 2

    print(f"Wrote {args.output} ({len(section.splitlines())} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
