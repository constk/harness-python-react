"""Pydantic model for the `/api/v1/health` endpoint."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from src.models._base import StrictModel


class HealthResponse(StrictModel, strict=True):
    """Response body for `GET /api/v1/health`.

    The `version` field is populated at request time from
    `importlib.metadata.version("harness-python-react")` so the running
    container can be correlated with a `pyproject.toml` revision and a
    release tag without inspecting the image.
    """

    status: Literal["ok"] = Field(
        description="Liveness signal — always 'ok' if the process is responsive"
    )
    version: str = Field(description="Package version reported by importlib.metadata")
