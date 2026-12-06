"""Tests for the FastAPI scaffold (`/api/v1/health`, `/api/v1/echo`)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from opentelemetry.trace import SpanKind

from src.observability.spans import CODE_FUNCTION_NAME, HTTP_URL, URL_FULL

if TYPE_CHECKING:
    from fastapi.testclient import TestClient
    from opentelemetry.sdk.trace import ReadableSpan
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import (
        InMemorySpanExporter,
    )


def test_health_returns_ok_with_version(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert isinstance(body["version"], str)
    assert body["version"]  # non-empty


def test_health_response_rejects_unknown_keys() -> None:
    """The HealthResponse contract is StrictModel — extra keys raise."""
    from pydantic import ValidationError

    from src.models.health import HealthResponse

    try:
        HealthResponse(status="ok", version="0.1.0", extra="boom")  # type: ignore[call-arg]
    except ValidationError as exc:
        assert "extra" in str(exc)
    else:
        msg = "expected ValidationError on unknown key"
        raise AssertionError(msg)


def test_echo_returns_message(client: TestClient) -> None:
    response = client.get("/api/v1/echo", params={"msg": "hi"})
    assert response.status_code == 200
    assert response.json() == {"echoed": "hi"}


def test_echo_requires_msg_query_param(client: TestClient) -> None:
    response = client.get("/api/v1/echo")
    assert response.status_code == 422  # FastAPI's missing-required-query default


def test_session_store_create_and_get() -> None:
    """Sessions store roundtrip — pattern test (not exercised by an endpoint)."""
    from src.api.sessions import SessionStore

    store = SessionStore()
    info = store.create()
    assert info.message_count == 0

    fetched = store.get(str(info.session_id))
    assert fetched is not None
    assert fetched.session_id == info.session_id

    store.set_messages(str(info.session_id), [{"role": "user", "content": "hi"}])
    again = store.get(str(info.session_id))
    assert again is not None
    assert again.message_count == 1


def test_session_store_get_unknown_returns_none() -> None:
    from src.api.sessions import SessionStore

    store = SessionStore()
    assert store.get("does-not-exist") is None
    assert store.get_messages("does-not-exist") is None
    assert store.exists("does-not-exist") is False


def _span_named(spans: tuple[ReadableSpan, ...], name: str) -> ReadableSpan:
    matches = [s for s in spans if s.name == name]
    assert len(matches) == 1, [s.name for s in spans]
    return matches[0]


@pytest.mark.parametrize(
    ("path", "params", "span_name", "function"),
    [
        ("/api/v1/health", {}, "api.health", "src.api.routes.health"),
        ("/api/v1/echo", {"msg": "hi"}, "api.echo", "src.api.routes.echo"),
    ],
)
def test_handler_runs_inside_agent_span_under_server_span(
    exporter: InMemorySpanExporter,
    client: TestClient,
    path: str,
    params: dict[str, str],
    span_name: str,
    function: str,
) -> None:
    assert client.get(path, params=params).status_code == 200

    spans = exporter.get_finished_spans()
    handler = _span_named(spans, span_name)
    server = _span_named(spans, f"GET {path}")
    assert server.kind is SpanKind.SERVER
    assert handler.parent is not None
    assert handler.parent.span_id == server.context.span_id
    assert dict(handler.attributes or {}) == {CODE_FUNCTION_NAME: function}


@pytest.mark.parametrize(
    ("path", "host"),
    [
        ("/api/v1/echo?msg=secret-ish&token=tok", None),
        ("/api/v1/nope?msg=secret-ish&token=tok", None),
        ("/api/v1/echo?msg=secret-ish&token=tok", "[bad"),
        ("/api/v1/echo?msg=secret-ish&token=tok", "h#frag"),
    ],
)
def test_query_string_reaches_no_span(
    exporter: InMemorySpanExporter,
    client: TestClient,
    path: str,
    host: str | None,
) -> None:
    client.get(path, headers={"Host": host} if host else None)

    spans = exporter.get_finished_spans()
    assert spans
    for span in spans:
        attrs = repr(dict(span.attributes or {}))
        assert "secret-ish" not in attrs, (span.name, attrs)
        assert "token=tok" not in attrs, (span.name, attrs)
    server = next(s for s in spans if s.kind is SpanKind.SERVER)
    server_attrs = server.attributes or {}
    url = server_attrs.get(HTTP_URL) or server_attrs.get(URL_FULL)
    assert str(url).endswith(path.split("?")[0])


def test_echo_validation_error_opens_no_handler_span(
    exporter: InMemorySpanExporter, client: TestClient
) -> None:
    assert client.get("/api/v1/echo").status_code == 422

    names = [s.name for s in exporter.get_finished_spans()]
    assert "GET /api/v1/echo" in names
    assert "api.echo" not in names
