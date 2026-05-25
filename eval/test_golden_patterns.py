"""LLM-eval pattern showcase — four worked cases that exercise the existing
tolerance modes against a real Azure OpenAI deployment.

Each case demonstrates a different eval *pattern* (see notes inside
`eval/golden_patterns.json`):

  - factual recall with exact_match
  - numeric reasoning with numeric_close
  - free-form definitional with semantic_similar
  - structured-output adherence with exact_match

This file is *skipped entirely* unless the Azure OpenAI env vars are set
(`AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_DEPLOYMENT`).
Run with::

    uv sync --extra eval --extra dev
    AZURE_OPENAI_ENDPOINT=... AZURE_OPENAI_API_KEY=... \\
      AZURE_OPENAI_DEPLOYMENT=... uv run pytest eval/test_golden_patterns.py

The toy `eval/test_golden_qa.py` runs without any credentials — that one
exercises the runner mechanics; this one exercises the runner against a
real model.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from src.eval.models import EvalCase
from src.eval.runner import EvalRunner, load_golden_dataset

_PATTERNS_PATH = Path(__file__).resolve().parent / "golden_patterns.json"
_REQUIRED_ENV = (
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_DEPLOYMENT",
)

_missing = [name for name in _REQUIRED_ENV if not os.environ.get(name)]
pytestmark = [
    pytest.mark.eval,
    pytest.mark.skipif(
        bool(_missing),
        reason=f"requires Azure OpenAI env vars: missing {', '.join(_missing)}",
    ),
]

patterns = load_golden_dataset(_PATTERNS_PATH)

# Sentinel passed to EvalRunner.judge_model. The runner threads this through
# to LLMClient.complete_json(model=...), where the Azure adapter discards it
# — Azure addresses by deployment name (set at adapter construction), not by
# the model parameter. Named constant makes the intent obvious to a reader
# of this fixture without needing to chase into the adapter.
_AZURE_DEPLOYMENT_SENTINEL = "azure-deployment-from-env"


@pytest.fixture(scope="module")
def runner() -> EvalRunner:
    """Construct the runner with one Azure client serving both roles
    (answer_fn and judge_client). Same deployment for cost simplicity;
    a real project might split subject and judge models."""
    from src.eval.adapters.azure_openai import AzureOpenAIClient

    client = AzureOpenAIClient()
    return EvalRunner(
        answer_fn=client.complete,
        judge_client=client,
        judge_model=_AZURE_DEPLOYMENT_SENTINEL,
    )


@pytest.mark.parametrize("case", patterns, ids=lambda c: c.id)
def test_golden_patterns(case: EvalCase, runner: EvalRunner) -> None:
    """Run one worked pattern case against the live Azure deployment."""
    result = runner.evaluate(case)
    assert result.pass_result, (
        f"[{case.id}] {case.category}/{case.difficulty}\n"
        f"Q: {case.question}\n"
        f"Expected: {case.expected_answer}\n"
        f"Got: {result.actual_answer}\n"
        f"Reason: {result.failure_reason}"
    )
