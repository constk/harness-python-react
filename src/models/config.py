"""Application configuration — pluggable LLM provider via environment variables.

The agent / eval harness call into an LLM through a single seam configured
at startup. Keep the seam provider-agnostic so the template doesn't lock
users into a specific vendor: the four ``LLM_*`` environment variables below
are all that's required to point at OpenAI, Anthropic, Azure OpenAI, a
self-hosted vLLM endpoint, or any OpenAI-compatible gateway.

Wired through `pydantic-settings` so the same value precedence applies for
local dev (`.env`), Docker (env), and CI (secrets):

    1. environment variable
    2. .env file
    3. default declared on the field below

A real production deployment would also want a vault-backed secret-manager
fetch for `LLM_API_KEY`; that's intentionally out of scope for the scaffold.
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Process-wide configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    llm_provider: str = Field(
        default="openai",
        description=(
            "Identifier for the LLM provider — used by the LLM-client seam to"
            " select the right SDK adapter. Examples: openai, anthropic,"
            " azure-openai, vllm."
        ),
    )
    llm_api_key: str = Field(
        default="",
        description=(
            "API key passed to the LLM provider. Empty in local dev when no"
            " LLM call is exercised; required when the eval harness or agent"
            " loop runs."
        ),
    )
    llm_base_url: str | None = Field(
        default=None,
        description=(
            "Optional base URL — set when pointing at Azure OpenAI, a"
            " self-hosted vLLM endpoint, or any OpenAI-compatible gateway."
            " Leave None to use the provider SDK's default."
        ),
    )
    llm_model: str = Field(
        default="gpt-4o-mini",
        description=(
            "Model identifier passed to the provider. Defaults to a small,"
            " inexpensive model so an accidental run doesn't burn credits."
        ),
    )


def get_settings() -> Settings:
    """Construct a fresh Settings instance.

    Not memoised — tests need to override env variables and re-construct.
    Production callers should hold a single instance at app-startup.
    """
    return Settings()
