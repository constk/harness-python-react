"""Azure OpenAI adapter implementing the eval-harness `LLMClient` Protocol.

Why Azure and not vanilla OpenAI: the eval slice is intentionally
provider-distinct from the rest of the harness (which uses Claude via
Claude Code). Demonstrates that the `LLMClient` Protocol does its job —
the eval core in `src/eval/judge.py` doesn't import the `openai` SDK
anywhere.

Env vars (read at construction time; all required except API version):

    AZURE_OPENAI_ENDPOINT        e.g. https://my-resource.openai.azure.com
    AZURE_OPENAI_API_KEY         the Azure resource key
    AZURE_OPENAI_DEPLOYMENT      deployment name, e.g. "gpt-4o-mini"
    AZURE_OPENAI_API_VERSION     optional; defaults to 2024-10-21

The `openai` SDK is an *optional* extra (`uv sync --extra eval`). Importing
this module does not require the SDK; only constructing `AzureOpenAIClient`
does. That keeps the rest of the harness importable on a stock
`uv sync --extra dev` checkout.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Mapping


class AzureOpenAIConfigError(RuntimeError):
    """Raised when required Azure OpenAI configuration is missing."""


_REQUIRED_ENV = (
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_DEPLOYMENT",
)
_DEFAULT_API_VERSION = "2024-10-21"


def _resolve_config(env: Mapping[str, str]) -> tuple[str, str, str, str]:
    """Read the four config values from env; raise with all missing names."""
    endpoint = env.get("AZURE_OPENAI_ENDPOINT", "")
    api_key = env.get("AZURE_OPENAI_API_KEY", "")
    deployment = env.get("AZURE_OPENAI_DEPLOYMENT", "")
    api_version = env.get("AZURE_OPENAI_API_VERSION", "") or _DEFAULT_API_VERSION

    missing = [name for name in _REQUIRED_ENV if not env.get(name)]
    if missing:
        raise AzureOpenAIConfigError(
            f"Missing required Azure OpenAI env vars: {', '.join(missing)}. "
            "See docs/EVAL_HARNESS.md for the full setup."
        )
    return endpoint, api_key, deployment, api_version


class AzureOpenAIClient:
    """Implements `src.eval.judge.LLMClient` against an Azure OpenAI deployment.

    Used in two roles by `eval/test_golden_patterns.py`:

      1. As the `answer_fn` — the thing whose output we are evaluating.
      2. As the `judge_client` — the LLM that scores `semantic_similar`
         cases. Same deployment serves both for cost simplicity; a real
         project might split judge and subject.
    """

    def __init__(self) -> None:
        endpoint, api_key, deployment, api_version = _resolve_config(os.environ)
        self._deployment = deployment

        # Lazy SDK import: keeps the module importable without `openai`
        # installed. Constructing the client without the extra is the
        # error case, not importing the module.
        try:
            from openai import AzureOpenAI
        except ImportError as exc:  # pragma: no cover - env-dependent
            raise AzureOpenAIConfigError(
                "openai SDK not installed. Run: uv sync --extra eval"
            ) from exc

        self._client: Any = AzureOpenAI(
            azure_endpoint=endpoint,
            api_key=api_key,
            api_version=api_version,
        )

    def complete(self, prompt: str) -> str:
        """Return the assistant's plain-text response to `prompt`.

        Used as the eval runner's `answer_fn`. Returns "" if the model
        returns no content (rare but possible for safety-filtered prompts).
        """
        response = self._client.chat.completions.create(
            model=self._deployment,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content or ""

    def complete_json(self, *, model: str, prompt: str) -> str:
        """Return the assistant's response as a raw JSON string.

        Implements the `LLMClient` Protocol. The `model` argument is
        accepted for Protocol conformance but ignored — Azure addresses
        by deployment name, set at construction time. Uses Azure's
        structured-output mode (`response_format={"type": "json_object"}`)
        to guarantee parseable JSON.
        """
        del model  # Azure dispatches by deployment, not model
        response = self._client.chat.completions.create(
            model=self._deployment,
            messages=[
                {
                    "role": "system",
                    "content": "Respond with valid JSON only. No prose, no markdown.",
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
        )
        return response.choices[0].message.content or "{}"
