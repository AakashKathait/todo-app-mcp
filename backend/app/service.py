"""Todo business logic.

This module is the single source of truth for *what a todo operation means*.
The REST router and the MCP tools are both thin wrappers over these functions,
so Claude and the web UI can never drift apart.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import Counter

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Todo, TodoPriority, TodoStatus
from app.schemas import TodoCreate, TodoFilters, TodoStats, TodoUpdate


class TodoNotFound(LookupError):
    """Raised when an id does not match any row."""

    def __init__(self, todo_id: uuid.UUID | str) -> None:
        self.todo_id = str(todo_id)
        super().__init__(f"No todo with id {self.todo_id}")


def _apply_filters(stmt: Select[tuple[Todo]], filters: TodoFilters) -> Select[tuple[Todo]]:
    if filters.status is not None:
        stmt = stmt.where(Todo.status == filters.status)
    elif not filters.include_done:
        stmt = stmt.where(Todo.status != TodoStatus.done)

    if filters.priority is not None:
        stmt = stmt.where(Todo.priority == filters.priority)

    if filters.tag:
        stmt = stmt.where(Todo.tags.contains([filters.tag.strip().lower()]))

    if filters.search:
        stmt = stmt.where(_search_predicate(filters.search))

    if filters.due_before is not None:
        stmt = stmt.where(Todo.due_date.is_not(None), Todo.due_date <= filters.due_before)

    return stmt


# ---------------------------------------------------------------------------
# Search
#
# Matches the title, the tags, and the notes. Results are ordered by how good
# the match is before the usual ordering kicks in, so someone typing "demo"
# gets the todo *called* "Demo" ahead of one merely tagged #demo, and both
# ahead of one that happens to mention the word in its notes.
# ---------------------------------------------------------------------------

# LIKE treats these as wildcards; a user typing "50%" means the characters.
_LIKE_ESCAPE = "\\"


def _escape_like(term: str) -> str:
    for char in ("\\", "%", "_"):
        term = term.replace(char, _LIKE_ESCAPE + char)
    return term


def _tags_as_text():
    """Tags flattened to one string, so a tag can be matched by substring."""
    return func.array_to_string(Todo.tags, " ")


def _search_predicate(raw: str):
    term = _escape_like(raw.strip())
    like = f"%{term}%"
    return or_(
        Todo.title.ilike(like, escape=_LIKE_ESCAPE),
        _tags_as_text().ilike(like, escape=_LIKE_ESCAPE),
        Todo.notes.ilike(like, escape=_LIKE_ESCAPE),
    )


def _search_rank(raw: str):
    """Lower is better. Title beats tags beats notes; exact beats prefix beats substring."""
    cleaned = raw.strip()
    term = _escape_like(cleaned)
    like = f"%{term}%"
    prefix = f"{term}%"

    return case(
        (func.lower(Todo.title) == cleaned.lower(), 0),
        (Todo.title.ilike(prefix, escape=_LIKE_ESCAPE), 1),
        (Todo.title.ilike(like, escape=_LIKE_ESCAPE), 2),
        (Todo.tags.contains([cleaned.lower()]), 3),
        (_tags_as_text().ilike(like, escape=_LIKE_ESCAPE), 4),
        else_=5,
    )


# Order: unfinished first, then most-urgent priority, then soonest due date
# (nulls last), then newest. This is the order both the UI and Claude see.
def _ordering(search: str | None = None) -> list:
    priority_rank = case(
        (Todo.priority == TodoPriority.high, 0),
        (Todo.priority == TodoPriority.medium, 1),
        else_=2,
    )
    status_rank = case(
        (Todo.status == TodoStatus.in_progress, 0),
        (Todo.status == TodoStatus.todo, 1),
        else_=2,
    )
    base = [
        status_rank,
        priority_rank,
        Todo.due_date.asc().nulls_last(),
        Todo.created_at.desc(),
    ]
    # Match quality outranks everything else, but only while searching.
    return [_search_rank(search), *base] if search else base


async def list_todos(session: AsyncSession, filters: TodoFilters) -> list[Todo]:
    stmt = _apply_filters(select(Todo), filters)
    stmt = stmt.order_by(*_ordering(filters.search)).limit(filters.limit).offset(filters.offset)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def count_todos(session: AsyncSession, filters: TodoFilters) -> int:
    stmt = _apply_filters(select(func.count()).select_from(Todo), filters)
    return int(await session.scalar(stmt) or 0)


async def get_todo(session: AsyncSession, todo_id: uuid.UUID) -> Todo:
    todo = await session.get(Todo, todo_id)
    if todo is None:
        raise TodoNotFound(todo_id)
    return todo


async def create_todo(session: AsyncSession, payload: TodoCreate) -> Todo:
    todo = Todo(
        title=payload.title,
        notes=payload.notes,
        status=payload.status,
        priority=payload.priority,
        due_date=payload.due_date,
        tags=payload.tags,
    )
    if payload.status is TodoStatus.done:
        todo.completed_at = dt.datetime.now(dt.UTC)

    session.add(todo)
    await session.commit()
    await session.refresh(todo)
    return todo


async def update_todo(session: AsyncSession, todo_id: uuid.UUID, payload: TodoUpdate) -> Todo:
    todo = await get_todo(session, todo_id)

    # exclude_unset keeps "not mentioned" distinct from "explicitly set to null",
    # which matters a lot when Claude sends a partial update.
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(todo, field, value)

    await session.commit()
    await session.refresh(todo)
    return todo


async def set_status(session: AsyncSession, todo_id: uuid.UUID, status: TodoStatus) -> Todo:
    return await update_todo(session, todo_id, TodoUpdate(status=status))


async def delete_todo(session: AsyncSession, todo_id: uuid.UUID) -> Todo:
    todo = await get_todo(session, todo_id)
    await session.delete(todo)
    await session.commit()
    return todo


async def stats(session: AsyncSession) -> TodoStats:
    today = dt.date.today()

    status_rows = await session.execute(
        select(Todo.status, func.count()).group_by(Todo.status)
    )
    by_status = {status.value: count for status, count in status_rows}

    priority_rows = await session.execute(
        select(Todo.priority, func.count()).group_by(Todo.priority)
    )
    by_priority = {priority.value: count for priority, count in priority_rows}

    overdue = await session.scalar(
        select(func.count())
        .select_from(Todo)
        .where(
            Todo.status != TodoStatus.done,
            Todo.due_date.is_not(None),
            Todo.due_date < today,
        )
    )
    due_today = await session.scalar(
        select(func.count())
        .select_from(Todo)
        .where(Todo.status != TodoStatus.done, Todo.due_date == today)
    )

    tag_rows = await session.execute(select(Todo.tags).where(func.cardinality(Todo.tags) > 0))
    tag_counter: Counter[str] = Counter()
    for (tags,) in tag_rows:
        tag_counter.update(tags)

    return TodoStats(
        total=sum(by_status.values()),
        todo=by_status.get("todo", 0),
        in_progress=by_status.get("in_progress", 0),
        done=by_status.get("done", 0),
        overdue=int(overdue or 0),
        due_today=int(due_today or 0),
        by_priority={
            level: by_priority.get(level, 0) for level in ("high", "medium", "low")
        },
        top_tags=dict(tag_counter.most_common(10)),
    )
