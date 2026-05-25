"""Offline unit tests for the Azure OpenAI eval adapter.

These tests never hit the network. The `openai` SDK is replaced at the
`sys.modules` level so the adapter's lazy import resolves to a `MagicMock`,
which lets us assert on the constructor arguments and the chat-completions
call shape without an API key.

The live-credential path is exercised by `eval/test_golden_patterns.py`,
which is skipped on stock checkouts.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.eval.adapters.azure_openai import (
    _DEFAULT_API_VERSION,
    AzureOpenAIClient,
    AzureOpenAIConfigError,
    _resolve_config,
)

# ---------------------------------------------------------------------------
# _resolve_config — pure function, no SDK involved
# ---------------------------------------------------------------------------


class TestResolveConfig:
    """`_resolve_config` reads env, applies the default API version, and
    raises a single `AzureOpenAIConfigError` naming every missing var."""

    def test_returns_env_values_with_default_api_version(self) -> None:
        env = {
            "AZURE_OPENAI_ENDPOINT": "https://x.openai.azure.com",
            "AZURE_OPENAI_API_KEY": "key",
            "AZURE_OPENAI_DEPLOYMENT": "gpt-4o-mini",
        }
        endpoint, key, deploy, version = _resolve_config(env)
        assert endpoint == "https://x.openai.azure.com"
        assert key == "key"
        assert deploy == "gpt-4o-mini"
        assert version == _DEFAULT_API_VERSION

    def test_explicit_api_version_overrides_default(self) -> None:
        env = {
            "AZURE_OPENAI_ENDPOINT": "https://x.openai.azure.com",
            "AZURE_OPENAI_API_KEY": "key",
            "AZURE_OPENAI_DEPLOYMENT": "deploy",
            "AZURE_OPENAI_API_VERSION": "2025-01-01",
        }
        _, _, _, version = _resolve_config(env)
        assert version == "2025-01-01"

    def test_empty_api_version_falls_back_to_default(self) -> None:
        env = {
            "AZURE_OPENAI_ENDPOINT": "https://x.openai.azure.com",
            "AZURE_OPENAI_API_KEY": "key",
            "AZURE_OPENAI_DEPLOYMENT": "deploy",
            "AZURE_OPENAI_API_VERSION": "",
        }
        _, _, _, version = _resolve_config(env)
        assert version == _DEFAULT_API_VERSION

    def test_raises_listing_all_missing_when_none_set(self) -> None:
        with pytest.raises(AzureOpenAIConfigError) as exc:
            _resolve_config({})
        msg = str(exc.value)
        assert "AZURE_OPENAI_ENDPOINT" in msg
        assert "AZURE_OPENAI_API_KEY" in msg
        assert "AZURE_OPENAI_DEPLOYMENT" in msg

    def test_raises_listing_only_missing(self) -> None:
        env = {
            "AZURE_OPENAI_ENDPOINT": "x",
            "AZURE_OPENAI_DEPLOYMENT": "d",
            # AZURE_OPENAI_API_KEY missing
        }
        with pytest.raises(AzureOpenAIConfigError) as exc:
            _resolve_config(env)
        msg = str(exc.value)
        assert "AZURE_OPENAI_API_KEY" in msg
        assert "AZURE_OPENAI_ENDPOINT" not in msg
        assert "AZURE_OPENAI_DEPLOYMENT" not in msg


# ---------------------------------------------------------------------------
# AzureOpenAIClient — SDK is mocked at sys.modules level
# ---------------------------------------------------------------------------


@pytest.fixture
def _env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Populate the three required env vars with test values."""
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://x.openai.azure.com")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "test-deploy")
    monkeypatch.delenv("AZURE_OPENAI_API_VERSION", raising=False)


@pytest.fixture
def _mock_openai(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    """Install a fake `openai` module exporting a `AzureOpenAI` constructor.

    The adapter's lazy `from openai import AzureOpenAI` will resolve to the
    `MagicMock` returned here, so call-args assertions work without any SDK
    installed.
    """
    mock_constructor = MagicMock(name="AzureOpenAI")
    fake_module = SimpleNamespace(AzureOpenAI=mock_constructor)
    monkeypatch.setitem(sys.modules, "openai", fake_module)
    return mock_constructor


class TestAzureOpenAIClientConstruction:
    """Constructor wires env config into the SDK client and surfaces clear
    errors when prerequisites are missing."""

    def test_init_constructs_sdk_with_resolved_env_config(
        self, _env: None, _mock_openai: MagicMock
    ) -> None:
        AzureOpenAIClient()
        _mock_openai.assert_called_once_with(
            azure_endpoint="https://x.openai.azure.com",
            api_key="test-key",
            api_version=_DEFAULT_API_VERSION,
        )

    def test_init_passes_explicit_api_version(
        self,
        _env: None,
        _mock_openai: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("AZURE_OPENAI_API_VERSION", "2025-01-01")
        AzureOpenAIClient()
        kwargs = _mock_openai.call_args.kwargs
        assert kwargs["api_version"] == "2025-01-01"

    def test_init_raises_when_env_missing(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        for name in (
            "AZURE_OPENAI_ENDPOINT",
            "AZURE_OPENAI_API_KEY",
            "AZURE_OPENAI_DEPLOYMENT",
        ):
            monkeypatch.delenv(name, raising=False)
        with pytest.raises(AzureOpenAIConfigError, match="AZURE_OPENAI_ENDPOINT"):
            AzureOpenAIClient()

    def test_init_raises_when_openai_sdk_missing(
        self,
        _env: None,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        # Force the lazy import inside __init__ to ImportError. Setting the
        # module to None makes `from openai import AzureOpenAI` raise the
        # exact ImportError the adapter catches.
        monkeypatch.setitem(sys.modules, "openai", None)
        with pytest.raises(AzureOpenAIConfigError, match="openai SDK not installed"):
            AzureOpenAIClient()


class TestAzureOpenAIClientCalls:
    """`complete` and `complete_json` dispatch correctly to the SDK and
    return the assistant message content."""

    @staticmethod
    def _mock_response(content: str | None) -> MagicMock:
        """Build a ChatCompletion-shaped MagicMock with the given content."""
        message = MagicMock()
        message.content = content
        choice = MagicMock()
        choice.message = message
        response = MagicMock()
        response.choices = [choice]
        return response

    def test_complete_json_uses_structured_output_mode(
        self, _env: None, _mock_openai: MagicMock
    ) -> None:
        sdk_instance = _mock_openai.return_value
        sdk_instance.chat.completions.create.return_value = self._mock_response(
            '{"ok": true}'
        )

        client = AzureOpenAIClient()
        body = client.complete_json(model="ignored-per-Protocol", prompt="judge this")

        assert body == '{"ok": true}'
        call = sdk_instance.chat.completions.create.call_args
        assert call.kwargs["model"] == "test-deploy"
        assert call.kwargs["response_format"] == {"type": "json_object"}
        messages = call.kwargs["messages"]
        assert messages[0]["role"] == "system"
        assert "JSON" in messages[0]["content"]
        assert messages[1] == {"role": "user", "content": "judge this"}

    def test_complete_json_returns_empty_json_on_null_content(
        self, _env: None, _mock_openai: MagicMock
    ) -> None:
        sdk_instance = _mock_openai.return_value
        sdk_instance.chat.completions.create.return_value = self._mock_response(None)

        client = AzureOpenAIClient()
        assert client.complete_json(model="x", prompt="x") == "{}"

    def test_complete_dispatches_user_message_to_deployment(
        self, _env: None, _mock_openai: MagicMock
    ) -> None:
        sdk_instance = _mock_openai.return_value
        sdk_instance.chat.completions.create.return_value = self._mock_response("hi")

        client = AzureOpenAIClient()
        assert client.complete("say hi") == "hi"

        call = sdk_instance.chat.completions.create.call_args
        assert call.kwargs["model"] == "test-deploy"
        assert call.kwargs["messages"] == [{"role": "user", "content": "say hi"}]
        # complete() does not pin response_format — only complete_json does
        assert "response_format" not in call.kwargs

    def test_complete_returns_empty_string_on_null_content(
        self, _env: None, _mock_openai: MagicMock
    ) -> None:
        sdk_instance = _mock_openai.return_value
        sdk_instance.chat.completions.create.return_value = self._mock_response(None)

        client = AzureOpenAIClient()
        assert client.complete("x") == ""
