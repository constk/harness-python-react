"""Tracer provider setup, exporters, and auto-instrumentation."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
)

if TYPE_CHECKING:
    from fastapi import FastAPI


def setup_tracing() -> TracerProvider:
    """Create and configure the global tracer provider.

    Reads configuration from environment variables:

    - ``OTEL_SERVICE_NAME``           — Resource ``service.name`` attribute.
                                        Default ``harness-python-react``.
    - ``OTEL_EXPORTER``               — ``otlp`` (default) or ``console``.
    - ``OTEL_EXPORTER_OTLP_ENDPOINT`` — gRPC endpoint for OTLP exporter
                                        (default ``http://localhost:4317``;
                                        Jaeger via docker-compose).

    Returns the configured TracerProvider.
    """
    service_name = os.getenv("OTEL_SERVICE_NAME", "harness-python-react")
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)

    exporter_type = os.getenv("OTEL_EXPORTER", "otlp")

    if exporter_type == "console":
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
    else:
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter,
        )

        exporter = OTLPSpanExporter(endpoint=endpoint, insecure=True)
        provider.add_span_processor(BatchSpanProcessor(exporter))

    trace.set_tracer_provider(provider)
    return provider


def get_tracer(name: str) -> trace.Tracer:
    """Get a tracer from the global provider.

    Args:
        name: Logical name for the tracer, typically the module path.
    """
    return trace.get_tracer(name)


def instrument_fastapi(app: FastAPI) -> None:
    """Apply OpenTelemetry auto-instrumentation to a FastAPI application."""
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app)


def instrument_httpx() -> None:
    """Apply OpenTelemetry auto-instrumentation to httpx HTTP clients."""
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

    HTTPXClientInstrumentor().instrument()
