"""Tests for the subject-case sync extension to ``check_commit_types.py``.

#128 added a second axis to the existing commit-type sync gate: the
subject-case constraint must match between commitizen's ``schema_pattern``
and pr-title.yml's ``subjectPattern``. Tests for the type-allowlist axis
(#91 / #92) live in ``test_check_commit_types.py``; this sibling file
isolates the subject-pattern tests so neither file approaches the
300-line cap.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

if TYPE_CHECKING:
    from types import ModuleType

    import pytest


def _load_script() -> ModuleType:
    script_path = (
        Path(__file__).parent.parent / ".github" / "scripts" / "check_commit_types.py"
    )
    spec = importlib.util.spec_from_file_location("check_commit_types", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cct = _load_script()


# ---------------------------------------------------------------------------
# commitizen_subject_pattern() — extracts the lookahead chunk from
# pyproject.toml's schema_pattern between `:\s` and the trailing `.+`.
# ---------------------------------------------------------------------------


class TestCommitizenSubjectExtraction:
    """commitizen_subject_pattern() extracts the right chunk from pyproject."""

    def test_extracts_negative_lookahead_when_present(self, tmp_path: Path) -> None:
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            "[tool.commitizen.customize]\n"
            "schema_pattern = "
            r"'^(feat|fix)(\([\w\-]+\))?!?:\s(?![A-Z][a-z]).+'"
            "\n",
            encoding="utf-8",
        )
        with patch.object(cct, "PYPROJECT", pyproject):
            assert cct.commitizen_subject_pattern() == "(?![A-Z][a-z])"

    def test_returns_empty_when_no_subject_constraint(self, tmp_path: Path) -> None:
        """Pre-#128 schema shape (just `.+` after `:\\s`) returns empty."""
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text(
            "[tool.commitizen.customize]\n"
            "schema_pattern = "
            r"'^(feat|fix)(\([\w\-]+\))?!?:\s.+'"
            "\n",
            encoding="utf-8",
        )
        with patch.object(cct, "PYPROJECT", pyproject):
            assert cct.commitizen_subject_pattern() == ""

    def test_returns_empty_when_schema_absent(self, tmp_path: Path) -> None:
        pyproject = tmp_path / "pyproject.toml"
        pyproject.write_text("[tool.other]\nfoo = 1\n", encoding="utf-8")
        with patch.object(cct, "PYPROJECT", pyproject):
            assert cct.commitizen_subject_pattern() == ""


# ---------------------------------------------------------------------------
# pr_title_subject_pattern() — extracts the YAML subjectPattern field and
# strips `^` / `.+$` anchors so the comparison with commitizen normalises.
# ---------------------------------------------------------------------------


class TestPrTitleSubjectExtraction:
    """pr_title_subject_pattern() parses YAML and strips anchors."""

    def test_extracts_and_strips_anchors(self, tmp_path: Path) -> None:
        yml = tmp_path / "pr-title.yml"
        yml.write_text(
            "jobs:\n"
            "  lint:\n"
            "    steps:\n"
            "      - uses: amannn/action-semantic-pull-request@abc\n"
            "        with:\n"
            "          types: |\n"
            "            feat\n"
            "          subjectPattern: '^(?![A-Z][a-z]).+$'\n",
            encoding="utf-8",
        )
        with patch.object(cct, "PR_TITLE_YML", yml):
            assert cct.pr_title_subject_pattern() == "(?![A-Z][a-z])"

    def test_returns_empty_when_field_absent(self, tmp_path: Path) -> None:
        yml = tmp_path / "pr-title.yml"
        yml.write_text(
            "jobs:\n"
            "  lint:\n"
            "    steps:\n"
            "      - uses: amannn/action-semantic-pull-request@abc\n"
            "        with:\n"
            "          types: |\n"
            "            feat\n",
            encoding="utf-8",
        )
        with patch.object(cct, "PR_TITLE_YML", yml):
            assert cct.pr_title_subject_pattern() == ""


# ---------------------------------------------------------------------------
# main() with subject-pattern axis
# ---------------------------------------------------------------------------


def _setup_both(
    tmp_path: Path,
    cz_subject: str,
    pr_subject: str,
) -> tuple[Path, Path]:
    """Stub PYPROJECT + PR_TITLE_YML with the given subject-case patterns."""
    cz_extra = cz_subject if cz_subject else ""
    cz_pattern = (
        r"^(feat|fix|docs|test|refactor|chore|release)(\([\w\-]+\))?!?:\s"
        f"{cz_extra}.+"
    )
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        f"[tool.commitizen.customize]\nschema_pattern = '{cz_pattern}'\n",
        encoding="utf-8",
    )
    pr_field = f"          subjectPattern: '^{pr_subject}.+$'\n" if pr_subject else ""
    yml = tmp_path / "pr-title.yml"
    yml.write_text(
        "jobs:\n"
        "  lint:\n"
        "    steps:\n"
        "      - uses: amannn/action-semantic-pull-request@abc\n"
        "        with:\n"
        "          types: |\n"
        "            feat\n            fix\n            docs\n            test\n"
        "            refactor\n            chore\n            release\n"
        f"{pr_field}",
        encoding="utf-8",
    )
    return pyproject, yml


def test_main_subjects_match_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pyproject, yml = _setup_both(tmp_path, "(?![A-Z][a-z])", "(?![A-Z][a-z])")
    with (
        patch.object(cct, "PYPROJECT", pyproject),
        patch.object(cct, "PR_TITLE_YML", yml),
    ):
        assert cct.main() == 0
    out = capsys.readouterr().out
    assert "Subject-case constraint in sync" in out


def test_main_subject_drift_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """commitizen has the constraint, pr-title.yml doesn't → fail."""
    pyproject, yml = _setup_both(tmp_path, "(?![A-Z][a-z])", "")
    with (
        patch.object(cct, "PYPROJECT", pyproject),
        patch.object(cct, "PR_TITLE_YML", yml),
    ):
        assert cct.main() == 1
    err = capsys.readouterr().out
    assert "subject-case constraint" in err
    assert "out of sync" in err


def test_main_both_subjects_empty_warns_not_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Both empty (pre-#128 shape) → warn, don't block."""
    pyproject, yml = _setup_both(tmp_path, "", "")
    with (
        patch.object(cct, "PYPROJECT", pyproject),
        patch.object(cct, "PR_TITLE_YML", yml),
    ):
        assert cct.main() == 0
    out = capsys.readouterr().out
    assert "::warning::" in out
    assert "subject-case" in out


# ---------------------------------------------------------------------------
# #154 — schema rejects double-space-then-Title-Case (`feat:  Add thing`)
# ---------------------------------------------------------------------------
#
# The schema_pattern landed in #128 used `:\s` (single whitespace), which the
# negative lookahead `(?![A-Z][a-z])` then anchors to the *first* non-space
# character. With `\s` consuming exactly one space, `feat:  Add thing` (two
# spaces) bypassed the constraint: `\s` ate the first space, the lookahead
# saw the second space (not `[A-Z]`), succeeded, and `.+` swallowed the
# Title-Case subject. #154 widens to `\s+` so the lookahead anchors to the
# first non-whitespace character regardless of run length.
#
# These tests exercise the LIVE pyproject.toml schema_pattern (not a fixture)
# so a future regression that drops back to `\s` fails here.


def _live_schema_pattern() -> re.Pattern[str]:
    import tomllib  # local import — stdlib, only this test class needs it

    data = tomllib.loads(cct.PYPROJECT.read_text(encoding="utf-8"))
    schema: str = data["tool"]["commitizen"]["customize"]["schema_pattern"]
    return re.compile(schema)


class TestSchemaRejectsTitleCaseRegardlessOfSpaceCount:
    """The negative lookahead must anchor to the first non-whitespace char."""

    def test_single_space_lowercase_subject_passes(self) -> None:
        assert _live_schema_pattern().fullmatch("feat: add thing")

    def test_single_space_title_case_subject_fails(self) -> None:
        assert not _live_schema_pattern().fullmatch("feat: Add thing")

    def test_double_space_lowercase_subject_passes(self) -> None:
        """Liberal on input shape — multi-space after `:` is unusual but not banned."""
        assert _live_schema_pattern().fullmatch("feat:  add thing")

    def test_double_space_title_case_subject_fails(self) -> None:
        """The #154 regression — pre-fix this passed silently."""
        assert not _live_schema_pattern().fullmatch("feat:  Add thing")

    def test_triple_space_title_case_subject_fails(self) -> None:
        """Liberal `\\s+` keeps anchoring regardless of run length."""
        assert not _live_schema_pattern().fullmatch("feat:   Add thing")

    def test_subject_starting_with_uppercase_acronym_passes(self) -> None:
        """`CI failure` is two-uppercase-letters — lookahead `[A-Z][a-z]` ignores it."""
        assert _live_schema_pattern().fullmatch("feat: CI failure")
