"""Tests for src/observability/ — tracing, logging, span helpers."""

from __future__ import annotations

import json
import logging
from io import StringIO
from typing import TYPE_CHECKING

from opentelemetry import trace

from src.observability.logging import _JSONFormatter, setup_logging
from src.observability.spans import (
    GENAI_CONVERSATION_ID,
    GENAI_OPERATION_NAME,
    GENAI_REQUEST_MODEL,
    GENAI_TOOL_NAME,
    HTTP_URL,
    URL_FULL,
    URL_QUERY,
    agent_span,
    set_span_attributes,
)
from src.observability.tracing import strip_query_from_server_span

if TYPE_CHECKING:
    import pytest
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter,
    )


def test_agent_span_records(exporter: InMemorySpanExporter) -> None:
    with agent_span("op", attributes={GENAI_OPERATION_NAME: "echo"}):
        pass

    spans = exporter.get_finished_spans()
    assert len(spans) == 1
    assert spans[0].name == "op"
    attrs = dict(spans[0].attributes or {})
    assert attrs[GENAI_OPERATION_NAME] == "echo"


def test_set_span_attributes_skips_none(exporter: InMemorySpanExporter) -> None:
    with agent_span("op") as span:
        set_span_attributes(
            span,
            **{
                GENAI_REQUEST_MODEL: "gpt-4o-mini",
                GENAI_CONVERSATION_ID: None,
                GENAI_TOOL_NAME: "echo_tool",
            },
        )

    spans = exporter.get_finished_spans()
    attrs = dict(spans[0].attributes or {})
    assert attrs[GENAI_REQUEST_MODEL] == "gpt-4o-mini"
    assert attrs[GENAI_TOOL_NAME] == "echo_tool"
    assert GENAI_CONVERSATION_ID not in attrs


def test_semconv_attributes_have_dotted_names() -> None:
    """Sanity check: every exported semconv key uses the official dotted form."""
    for key in (
        GENAI_CONVERSATION_ID,
        GENAI_REQUEST_MODEL,
        GENAI_OPERATION_NAME,
        GENAI_TOOL_NAME,
    ):
        assert key.startswith("gen_ai.")


def test_json_formatter_emits_trace_and_span_ids() -> None:
    formatter = _JSONFormatter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="test.py",
        lineno=1,
        msg="hello %s",
        args=("world",),
        exc_info=None,
    )
    record.otelTraceID = "abc123"
    record.otelSpanID = "def456"

    payload = json.loads(formatter.format(record))
    assert payload["message"] == "hello world"
    assert payload["trace_id"] == "abc123"
    assert payload["span_id"] == "def456"


def test_setup_logging_attaches_json_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    setup_logging()

    root = logging.getLogger()
    assert root.level == logging.DEBUG
    assert any(isinstance(h.formatter, _JSONFormatter) for h in root.handlers)

    # Round-trip: emit a log record and assert the JSON is single-line valid.
    handler = next(h for h in root.handlers if isinstance(h.formatter, _JSONFormatter))
    assert isinstance(handler, logging.StreamHandler)
    buf = StringIO()
    handler.setStream(buf)
    root.info("ping")
    line = buf.getvalue().strip()
    assert "\n" not in line
    parsed = json.loads(line)
    assert parsed["message"] == "ping"
    assert parsed["level"] == "INFO"


def test_strip_query_scrubs_new_and_old_url_semconv(
    exporter: InMemorySpanExporter,
) -> None:
    with agent_span(
        "server",
        attributes={
            HTTP_URL: "http://h/api/v1/echo?msg=x",
            URL_FULL: "http://h/api/v1/echo?msg=x",
            URL_QUERY: "msg=x",
        },
    ) as span:
        strip_query_from_server_span(span, {})

    attrs = dict(exporter.get_finished_spans()[0].attributes or {})
    assert attrs[HTTP_URL] == "http://h/api/v1/echo"
    assert attrs[URL_FULL] == "http://h/api/v1/echo"
    assert attrs[URL_QUERY] == ""


def test_strip_query_ignores_non_recording_span() -> None:
    strip_query_from_server_span(trace.INVALID_SPAN, {})
