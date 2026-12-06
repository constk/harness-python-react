"""Tracer provider setup, exporters, and auto-instrumentation."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING, Any

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
)

from src.observability.spans import HTTP_URL, URL_FULL, URL_QUERY

if TYPE_CHECKING:
    from fastapi import FastAPI

# Header values the instrumentation must never record, even if someone opts
# into header capture via OTEL_INSTRUMENTATION_HTTP_CAPTURE_HEADERS_*.
SANITIZED_HEADERS = ["authorization", "cookie", "set-cookie", "x-api-key"]


def setup_tracing() -> TracerProvider:
    """Create and configure the global tracer provider.

    Reads configuration from environment variables:

    - ``OTEL_SERVICE_NAME``           — Resource ``service.name`` attribute.
                                        Default ``harness-python-react``.
    - ``OTEL_EXPORTER``               — ``otlp`` (default), ``console``, or
                                        ``none`` (no exporter; tests attach
                                        their own in-memory one).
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
    elif exporter_type != "none":
        endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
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


def strip_query_from_server_span(span: trace.Span, _scope: dict[str, Any]) -> None:
    """Drop the query string from the server span's URL attributes.

    Query parameters are client input (e.g. ``/echo?msg=``) and must not reach
    the trace backend. The ASGI instrumentation only redacts a few
    signature-style keys, so scrub the whole query instead. Only SDK spans
    expose their attributes; swapping in a non-SDK provider disables this.
    """
    if not span.is_recording() or not isinstance(span, ReadableSpan):
        return
    attributes = span.attributes or {}
    for key in (HTTP_URL, URL_FULL):
        value = attributes.get(key)
        if isinstance(value, str):
            # Cut at "?" rather than parse: the host comes from the client's
            # Host header, and values like "[bad" or "h#frag" defeat urlsplit.
            span.set_attribute(key, value.partition("?")[0])
    if URL_QUERY in attributes:
        span.set_attribute(URL_QUERY, "")


def instrument_fastapi(app: FastAPI) -> None:
    """Apply OpenTelemetry auto-instrumentation to a FastAPI application."""
    FastAPIInstrumentor.instrument_app(
        app,
        server_request_hook=strip_query_from_server_span,
        http_capture_headers_sanitize_fields=SANITIZED_HEADERS,
    )


def instrument_httpx() -> None:
    """Apply OpenTelemetry auto-instrumentation to httpx HTTP clients."""
    HTTPXClientInstrumentor().instrument()
