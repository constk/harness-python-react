"""Tests for ``src.tools.registry`` — happy path, unknown tool, bad input."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.tools.registry import (
    EchoToolInput,
    EchoToolOutput,
    Registry,
    UnknownToolError,
    echo_tool,
    registry,
)


def test_module_registry_resolves_echo() -> None:
    """The module-global registry has the echo tool wired at import."""
    assert "echo" in registry.names()


def test_dispatch_happy_path() -> None:
    output = registry.dispatch("echo", {"msg": "hello"})
    assert isinstance(output, EchoToolOutput)
    assert output.echoed == "hello"


def test_dispatch_unknown_tool_raises() -> None:
    with pytest.raises(UnknownToolError, match="Unknown tool 'nope'"):
        registry.dispatch("nope", {})


def test_dispatch_rejects_bad_input() -> None:
    """Wrong-typed payload triggers Pydantic ValidationError, not a runtime crash."""
    with pytest.raises(ValidationError):
        registry.dispatch("echo", {"msg": 123})  # msg must be str


def test_dispatch_rejects_unknown_keys() -> None:
    """StrictModel input schema rejects unknown keys — extra='forbid' propagates."""
    with pytest.raises(ValidationError):
        registry.dispatch("echo", {"msg": "hi", "boom": True})


def test_register_rejects_duplicate_names() -> None:
    """Registering twice under the same name is a programmer error."""
    local = Registry()
    local.register("echo", EchoToolInput)(echo_tool)
    with pytest.raises(ValueError, match="already registered"):
        local.register("echo", EchoToolInput)(echo_tool)


def test_local_registry_isolation() -> None:
    """Multiple registries don't share state."""
    a = Registry()
    b = Registry()
    a.register("echo", EchoToolInput)(echo_tool)
    assert a.names() == ["echo"]
    assert b.names() == []
