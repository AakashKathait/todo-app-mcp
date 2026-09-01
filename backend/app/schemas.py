"""Pydantic request / response models shared by the REST API and MCP tools."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models import TodoPriority, TodoStatus

Title = Annotated[str, Field(min_length=1, max_length=500)]


def _clean_tags(tags: list[str] | None) -> list[str]:
    """Lowercase, trim, de-duplicate — order preserved."""
    if not tags:
        return []
    seen: dict[str, None] = {}
    for tag in tags:
        cleaned = tag.strip().lower()
        if cleaned:
            seen.setdefault(cleaned, None)
    return list(seen)


class TodoCreate(BaseModel):
    title: Title = Field(description="What needs doing.")
    notes: str | None = Field(default=None, description="Optional longer detail.")
    status: TodoStatus = Field(default=TodoStatus.todo)
    priority: TodoPriority = Field(default=TodoPriority.medium)
    due_date: dt.date | None = Field(default=None, description="Due date, YYYY-MM-DD.")
    tags: list[str] = Field(default_factory=list, description="Free-form labels.")

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("title cannot be blank")
        return stripped

    @field_validator("tags")
    @classmethod
    def _normalise_tags(cls, value: list[str]) -> list[str]:
        return _clean_tags(value)


class TodoUpdate(BaseModel):
    """Every field optional: omitted fields are left untouched."""

    title: Title | None = None
    notes: str | None = None
    status: TodoStatus | None = None
    priority: TodoPriority | None = None
    due_date: dt.date | None = None
    tags: list[str] | None = None

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("title cannot be blank")
        return stripped

    @field_validator("tags")
    @classmethod
    def _normalise_tags(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _clean_tags(value)


class TodoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    notes: str | None
    status: TodoStatus
    priority: TodoPriority
    due_date: dt.date | None
    tags: list[str]
    created_at: dt.datetime
    updated_at: dt.datetime
    completed_at: dt.datetime | None


class TodoFilters(BaseModel):
    """Query filters shared by `GET /api/todos` and the `list_todos` tool."""

    status: TodoStatus | None = None
    priority: TodoPriority | None = None
    tag: str | None = None
    search: str | None = Field(
        default=None,
        description=(
            "Case-insensitive match on title, tags and notes, ranked by match "
            "quality: exact title, title prefix, title substring, exact tag, "
            "tag substring, then notes."
        ),
    )
    due_before: dt.date | None = None
    include_done: bool = True
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class TodoStats(BaseModel):
    total: int
    todo: int
    in_progress: int
    done: int
    overdue: int
    due_today: int
    by_priority: dict[str, int]
    top_tags: dict[str, int]
