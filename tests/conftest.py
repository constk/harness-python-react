"""Pytest fixtures shared across the suite."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from src.api.main import app

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """FastAPI TestClient with the app's full lifespan exercised."""
    with TestClient(app) as test_client:
        yield test_client
