"""Pydantic models for session management."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field

from src.models._base import StrictModel


class SessionCreate(StrictModel, strict=True):
    """Request body for creating a new session (currently empty)."""


class SessionInfo(StrictModel, strict=True):
    """Public information about an existing session."""

    session_id: UUID = Field(description="Unique session identifier")
    created_at: datetime = Field(description="When the session was created")
    message_count: int = Field(
        default=0, description="Number of messages in the session"
    )
