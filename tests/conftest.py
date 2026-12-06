"""Pytest fixtures shared across the suite."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
    InMemorySpanExporter,
)

from src.api.main import app

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """FastAPI TestClient with the app's full lifespan exercised."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def exporter() -> InMemorySpanExporter:
    """Attach an in-memory span exporter to the (possibly pre-existing)
    global tracer provider. Clears captured spans on entry so each test
    sees a clean slate even when OTel's provider override has already
    been set by a prior test."""
    captured = InMemorySpanExporter()
    provider = trace.get_tracer_provider()
    if not isinstance(provider, TracerProvider):
        provider = TracerProvider()
        trace.set_tracer_provider(provider)
    provider.add_span_processor(SimpleSpanProcessor(captured))
    captured.clear()
    return captured
