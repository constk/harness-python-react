"""Tests for `.github/scripts/check_action_pins.py`.

Cover the policy buckets, the `parse_workflow` line extractor (including
trailing comments and missing `@ref`), and `main()` end-to-end against
fabricated workflow files in `tmp_path`.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / ".github" / "scripts" / "check_action_pins.py"


def _load_script() -> Any:
    spec = importlib.util.spec_from_file_location("check_action_pins", SCRIPT_PATH)
    if spec is None or spec.loader is None:
        msg = f"Could not load script at {SCRIPT_PATH}"
        raise RuntimeError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cap = _load_script()


# ---------- classify ----------


@pytest.mark.parametrize(
    "action,bucket",
    [
        ("astral-sh/setup-uv", "patch-tag"),
        ("actions/checkout", "major-tag"),
        ("actions/setup-python", "major-tag"),
        ("actions/setup-node", "major-tag"),
        ("actions/upload-artifact", "major-tag"),
        ("github/codeql-action", "major-tag"),
        ("github/codeql-action/init", "major-tag"),
        ("github/codeql-action/analyze", "major-tag"),
        ("aquasecurity/trivy-action", "third-party-sha"),
        ("gitleaks/gitleaks-action", "third-party-sha"),
        ("amannn/action-semantic-pull-request", "third-party-sha"),
        ("release-drafter/release-drafter", "third-party-sha"),
        ("some-other-org/random-action", "third-party-sha"),
    ],
)
def test_classify(action: str, bucket: str) -> None:
    assert cap.classify(action) == bucket


# ---------- validate_ref ----------


def _ref(action: str, pin: str, comment: str | None = None) -> Any:
    return cap.ActionRef(
        file=Path("dummy.yml"), line=1, action=action, pin=pin, comment=comment
    )


def test_validate_first_party_major_tag_ok() -> None:
    assert cap.validate_ref(_ref("actions/checkout", "v4")) is None


def test_validate_first_party_patch_tag_rejected() -> None:
    err = cap.validate_ref(_ref("actions/checkout", "v4.2.2"))
    assert err is not None
    assert "first-party" in err and "major tag" in err


def test_validate_first_party_sha_with_comment_ok() -> None:
    sha = "11bd71901bbe5b1630ceea73d27597364c9af683"
    assert cap.validate_ref(_ref("actions/checkout", sha, "# v4.2.2")) is None


def test_validate_first_party_sha_without_comment_rejected() -> None:
    sha = "11bd71901bbe5b1630ceea73d27597364c9af683"
    err = cap.validate_ref(_ref("actions/checkout", sha))
    assert err is not None and "missing trailing" in err


def test_validate_setup_uv_patch_tag_ok() -> None:
    assert cap.validate_ref(_ref("astral-sh/setup-uv", "v8.0.0")) is None


def test_validate_setup_uv_major_tag_rejected() -> None:
    err = cap.validate_ref(_ref("astral-sh/setup-uv", "v8"))
    assert err is not None
    assert "no floating major tag" in err


def test_validate_setup_uv_sha_with_comment_ok() -> None:
    sha = "cec208311dfd045dd5311c1add060b2062131d57"
    assert cap.validate_ref(_ref("astral-sh/setup-uv", sha, "# v8.0.0")) is None


def test_validate_third_party_tag_rejected() -> None:
    err = cap.validate_ref(_ref("release-drafter/release-drafter", "v6"))
    assert err is not None
    assert "third-party" in err and "SHA pin" in err


def test_validate_third_party_sha_with_comment_ok() -> None:
    sha = "48f256284bd46cdaab1048c3721360e808335d50"
    assert (
        cap.validate_ref(_ref("amannn/action-semantic-pull-request", sha, "# v6.1.1"))
        is None
    )


def test_validate_third_party_sha_without_comment_rejected() -> None:
    sha = "48f256284bd46cdaab1048c3721360e808335d50"
    err = cap.validate_ref(_ref("amannn/action-semantic-pull-request", sha))
    assert err is not None and "missing trailing" in err


def test_validate_partial_version_comment_accepted() -> None:
    # `# v5` is accepted — some upstream tags are major-only.
    sha = "a26af69be951a213d495a4c3e4e4022e16d87065"
    assert cap.validate_ref(_ref("actions/setup-python", sha, "# v5")) is None


def test_validate_comment_without_version_rejected() -> None:
    sha = "a26af69be951a213d495a4c3e4e4022e16d87065"
    err = cap.validate_ref(_ref("actions/setup-python", sha, "# pinned for security"))
    assert err is not None and "missing trailing" in err


def test_validate_missing_at_ref_rejected() -> None:
    err = cap.validate_ref(_ref("actions/checkout", ""))
    assert err is not None and "missing @ref" in err


def test_validate_third_party_short_hex_rejected() -> None:
    # Looks like a SHA but isn't 40 chars; falls through to tag-shape check.
    err = cap.validate_ref(_ref("aquasecurity/trivy-action", "abc123", "# v0.36.0"))
    assert err is not None  # third-party with non-SHA pin


# ---------- parse_workflow ----------


def test_parse_workflow_extracts_refs(tmp_path: Path) -> None:
    yml = tmp_path / "wf.yml"
    setup_python_sha = "a26af69be951a213d495a4c3e4e4022e16d87065"
    yml.write_text(
        "jobs:\n"
        "  build:\n"
        "    steps:\n"
        "      - uses: actions/checkout@v4\n"
        "      - uses: astral-sh/setup-uv@v8.0.0\n"
        f"      - uses: actions/setup-python@{setup_python_sha}  # v5\n"
        "      - run: echo hi\n",
        encoding="utf-8",
    )
    refs = cap.parse_workflow(yml)
    assert len(refs) == 3
    assert refs[0].action == "actions/checkout"
    assert refs[0].pin == "v4"
    assert refs[0].comment is None
    assert refs[1].action == "astral-sh/setup-uv"
    assert refs[1].pin == "v8.0.0"
    assert refs[2].action == "actions/setup-python"
    assert refs[2].comment == "# v5"


def test_parse_workflow_handles_missing_at_ref(tmp_path: Path) -> None:
    yml = tmp_path / "wf.yml"
    yml.write_text(
        "jobs:\n"
        "  build:\n"
        "    steps:\n"
        "      - uses: actions/checkout\n",  # malformed — no @ref
        encoding="utf-8",
    )
    refs = cap.parse_workflow(yml)
    assert len(refs) == 1
    assert refs[0].action == "actions/checkout"
    assert refs[0].pin == ""


# ---------- main() end-to-end ----------


def _setup_workflows_dir(tmp_path: Path, files: dict[str, str]) -> Path:
    """Create a tmp `.github/workflows/` and chdir into the parent."""
    wf_dir = tmp_path / ".github" / "workflows"
    wf_dir.mkdir(parents=True)
    for name, content in files.items():
        (wf_dir / name).write_text(content, encoding="utf-8")
    return tmp_path


def test_main_clean_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _setup_workflows_dir(
        tmp_path,
        {
            "ci.yml": (
                "jobs:\n  build:\n    steps:\n"
                "      - uses: actions/checkout@v4\n"
                "      - uses: astral-sh/setup-uv@v8.0.0\n"
            ),
        },
    )
    monkeypatch.chdir(tmp_path)
    assert cap.main() == 0
    assert "Action pins audit OK" in capsys.readouterr().out


def test_main_third_party_tag_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _setup_workflows_dir(
        tmp_path,
        {
            "release-drafter.yml": (
                "jobs:\n  draft:\n    steps:\n"
                "      - uses: release-drafter/release-drafter@v6\n"
            ),
        },
    )
    monkeypatch.chdir(tmp_path)
    assert cap.main() == 1
    out = capsys.readouterr().out
    assert "::error file=" in out
    assert "third-party" in out


def test_main_setup_uv_major_tag_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _setup_workflows_dir(
        tmp_path,
        {
            "ci.yml": (
                "jobs:\n  build:\n    steps:\n      - uses: astral-sh/setup-uv@v8\n"
            ),
        },
    )
    monkeypatch.chdir(tmp_path)
    assert cap.main() == 1
    out = capsys.readouterr().out
    assert "no floating major tag" in out


def test_main_no_workflow_files_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    assert cap.main() == 2
    assert "no workflow files" in capsys.readouterr().out


def test_main_no_workflows_dir_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cap.main() == 2
    assert "workflows dir not found" in capsys.readouterr().out
