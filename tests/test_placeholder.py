"""Placeholder so pytest does not exit with code 5 (no tests collected) on the
empty scaffold. Real tests land alongside #17 / #18 / #19; this file is
removed once those tests exist and exercise the suite."""

from __future__ import annotations


def test_placeholder() -> None:
    assert 1 + 1 == 2
