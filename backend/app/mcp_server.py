"""The MCP server Claude connects to.

Every tool here is a thin wrapper over `app.service`, i.e. exactly the code the
Next.js UI drives through the REST API. Claude and the browser are two clients
of one implementation.

Transport is Streamable HTTP, mounted onto the FastAPI app at `/mcp` (see
`app.main`), so a single process serves both the website and the connector.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app import service
from app.config import get_settings
from app.db import session_scope
from app.models import TodoPriority, TodoStatus
from app.schemas import TodoCreate, TodoFilters, TodoRead, TodoUpdate

settings = get_settings()

INSTRUCTIONS = """\
Read/write access to the user's todo list (the same list shown in their web app).

Guidelines:
- Call `list_todos` before acting on a todo the user described in words; you need
  its `id`, and titles are not unique.
- Dates are plain ISO dates (YYYY-MM-DD). Every response carries a `today` field —
  resolve "tomorrow", "next Friday" and similar against that, never against your
  own sense of the date.
- `update_todo` only changes the fields you pass; omitted fields are left alone.
  To erase a field rather than change it, list it in `clear`, e.g.
  `clear=["due_date"]` to drop a deadline.
- Prefer `complete_todo` over `update_todo(status="done")`; it reads better in
  the activity log.
- `delete_todo` is permanent and has no undo. Confirm with the user before
  deleting anything you were not explicitly asked to delete.
"""

mcp = MCPServer(
    name=settings.mcp_server_name,
    title="Todo List",
    version="0.1.0",
    instructions=INSTRUCTIONS,
)


# ---------------------------------------------------------------------------
# Tool result shapes
# ---------------------------------------------------------------------------
class TodoList(BaseModel):
    """A page of todos plus enough context for Claude to reason about dates."""

    today: dt.date
    count: int = Field(description="Number of todos in this response.")
    total_matching: int = Field(description="Total matching the filter, ignoring limit/offset.")
    todos: list[TodoRead]


class TodoResult(BaseModel):
    today: dt.date
    todo: TodoRead
    message: str


class DeleteResult(BaseModel):
    deleted_id: uuid.UUID
    title: str
    message: str


class StatsResult(BaseModel):
    today: dt.date
    total: int
    todo: int
    in_progress: int
    done: int
    overdue: int
    due_today: int
    by_priority: dict[str, int]
    top_tags: dict[str, int]


# Only the nullable fields. Title, status and priority always hold a value.
Clearable = Literal["notes", "due_date", "tags"]


def _today() -> dt.date:
    return dt.date.today()


@asynccontextmanager
async def _session() -> AsyncIterator[AsyncSession]:
    """A database session whose failures come back as text Claude can act on.

    Anything other than `ToolError` is reported to the model as a bare
    "Error executing tool <name>", which gives it nothing to recover from — so
    the two failures we actually expect are translated here.
    """
    try:
        async with session_scope() as session:
            yield session
    except service.TodoNotFound as exc:
        raise ToolError(
            f"No todo has id {exc.todo_id}. Call `list_todos` to get current ids "
            "— they change whenever a todo is deleted and recreated."
        ) from exc
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or 'value'}: {err['msg']}"
            for err in exc.errors()
        )
        raise ToolError(f"Those arguments aren't valid — {problems}") from exc


async def _fetch(todo_id: uuid.UUID) -> TodoRead:
    async with _session() as session:
        return TodoRead.model_validate(await service.get_todo(session, todo_id))


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
@mcp.tool(
    title="List todos",
    description=(
        "Search and filter the todo list. Use this to find a todo's id before "
        "updating, completing or deleting it."
    ),
)
async def list_todos(
    status: Annotated[
        TodoStatus | None, Field(description="Only todos in this state.")
    ] = None,
    priority: Annotated[
        TodoPriority | None, Field(description="Only todos at this priority.")
    ] = None,
    tag: Annotated[str | None, Field(description="Only todos carrying this tag.")] = None,
    search: Annotated[
        str | None,
        Field(
            description=(
                "Free-text search over titles, tags and notes. Best matches come "
                "first: a todo named for the term outranks one merely tagged with "
                "it, which outranks one that only mentions it in its notes."
            )
        ),
    ] = None,
    due_before: Annotated[
        dt.date | None, Field(description="Only todos due on or before this date (YYYY-MM-DD).")
    ] = None,
    include_done: Annotated[
        bool, Field(description="Set false to hide completed todos.")
    ] = True,
    limit: Annotated[int, Field(ge=1, le=200, description="Max todos to return.")] = 50,
) -> TodoList:
    filters = TodoFilters(
        status=status,
        priority=priority,
        tag=tag,
        search=search,
        due_before=due_before,
        include_done=include_done,
        limit=limit,
    )
    async with _session() as session:
        rows = await service.list_todos(session, filters)
        total = await service.count_todos(session, filters)

    return TodoList(
        today=_today(),
        count=len(rows),
        total_matching=total,
        todos=[TodoRead.model_validate(row) for row in rows],
    )


@mcp.tool(title="Get todo", description="Fetch a single todo by its id.")
async def get_todo(todo_id: uuid.UUID) -> TodoResult:
    todo = await _fetch(todo_id)
    return TodoResult(today=_today(), todo=todo, message=f"Found {todo.title!r}.")


@mcp.tool(
    title="Create todo",
    description=(
        "Add a new todo to the list. Returns the created todo, including its id. "
        "Pass status='in_progress' to start it straight away rather than creating "
        "it and updating it afterwards."
    ),
)
async def create_todo(
    title: Annotated[str, Field(min_length=1, description="Short description of the task.")],
    notes: Annotated[str | None, Field(description="Longer detail, if useful.")] = None,
    status: Annotated[
        TodoStatus,
        Field(
            description=(
                "State to create it in. Defaults to 'todo'; use 'in_progress' for "
                "something already underway, or 'done' to log work already finished."
            )
        ),
    ] = TodoStatus.todo,
    priority: Annotated[
        TodoPriority, Field(description="How urgent this is.")
    ] = TodoPriority.medium,
    due_date: Annotated[
        dt.date | None, Field(description="When it is due (YYYY-MM-DD).")
    ] = None,
    tags: Annotated[
        list[str] | None, Field(description="Labels such as ['work', 'urgent'].")
    ] = None,
) -> TodoResult:
    async with _session() as session:
        payload = TodoCreate(
            title=title,
            notes=notes,
            status=status,
            priority=priority,
            due_date=due_date,
            tags=tags or [],
        )
        created = await service.create_todo(session, payload)
        todo = TodoRead.model_validate(created)

    suffix = "" if todo.status is TodoStatus.todo else f" as {todo.status.value}"
    return TodoResult(today=_today(), todo=todo, message=f"Created {todo.title!r}{suffix}.")


@mcp.tool(
    title="Update todo",
    description=(
        "Change fields on an existing todo. Only the fields you pass are modified; "
        "everything else is left as-is."
    ),
)
async def update_todo(
    todo_id: uuid.UUID,
    title: Annotated[str | None, Field(description="New title.")] = None,
    notes: Annotated[str | None, Field(description="New notes (replaces existing).")] = None,
    status: Annotated[TodoStatus | None, Field(description="New state.")] = None,
    priority: Annotated[TodoPriority | None, Field(description="New priority.")] = None,
    due_date: Annotated[dt.date | None, Field(description="New due date (YYYY-MM-DD).")] = None,
    tags: Annotated[
        list[str] | None, Field(description="Replacement tag list (not merged).")
    ] = None,
    clear: Annotated[
        list[Clearable] | None,
        Field(
            description=(
                "Fields to empty out, e.g. ['due_date'] to remove a deadline. "
                "Omitting a field leaves it alone, so this is the only way to "
                "erase one. Title, status and priority always have a value and "
                "cannot be cleared — change them instead."
            )
        ),
    ] = None,
) -> TodoResult:
    # An omitted argument and an explicit null look identical by the time they
    # reach here, so "leave it alone" is inferred from absence and erasing a
    # field is a separate, deliberate instruction via `clear`.
    supplied = {
        key: value
        for key, value in {
            "title": title,
            "notes": notes,
            "status": status,
            "priority": priority,
            "due_date": due_date,
            "tags": tags,
        }.items()
        if value is not None
    }

    cleared = list(dict.fromkeys(clear or []))
    conflicts = sorted(set(cleared) & set(supplied))
    if conflicts:
        raise ToolError(
            f"Contradictory arguments: {', '.join(conflicts)} was given a value and "
            "also listed in `clear`. Do one or the other."
        )

    if not supplied and not cleared:
        raise ToolError(
            "Nothing to change — pass at least one of title, notes, status, "
            "priority, due_date or tags alongside todo_id, or use `clear` to "
            "empty a field."
        )

    # Passing these explicitly (rather than omitting them) is what marks them
    # 'set' for pydantic, so service.update_todo's exclude_unset lets them through.
    patch = dict(supplied)
    for field in cleared:
        patch[field] = [] if field == "tags" else None

    async with _session() as session:
        payload = TodoUpdate(**patch)
        updated = await service.update_todo(session, todo_id, payload)
        todo = TodoRead.model_validate(updated)

    described = sorted(supplied) + [f"cleared {field}" for field in cleared]
    changed = ", ".join(described)
    return TodoResult(today=_today(), todo=todo, message=f"Updated {changed} on {todo.title!r}.")


@mcp.tool(title="Complete todo", description="Mark a todo as done.")
async def complete_todo(todo_id: uuid.UUID) -> TodoResult:
    async with _session() as session:
        updated = await service.set_status(session, todo_id, TodoStatus.done)
        todo = TodoRead.model_validate(updated)
    return TodoResult(today=_today(), todo=todo, message=f"Completed {todo.title!r}.")


@mcp.tool(
    title="Reopen todo",
    description="Move a completed todo back to 'todo' or 'in_progress'.",
)
async def reopen_todo(
    todo_id: uuid.UUID,
    status: Annotated[
        Literal["todo", "in_progress"], Field(description="State to reopen into.")
    ] = "todo",
) -> TodoResult:
    async with _session() as session:
        updated = await service.set_status(session, todo_id, TodoStatus(status))
        todo = TodoRead.model_validate(updated)
    return TodoResult(today=_today(), todo=todo, message=f"Reopened {todo.title!r} as {status}.")


@mcp.tool(
    title="Delete todo",
    description="Permanently delete a todo. This cannot be undone — confirm with the user first.",
)
async def delete_todo(todo_id: uuid.UUID) -> DeleteResult:
    async with _session() as session:
        removed = await service.delete_todo(session, todo_id)
        title = removed.title

    return DeleteResult(
        deleted_id=todo_id, title=title, message=f"Deleted {title!r}. This cannot be undone."
    )


@mcp.tool(
    title="Todo statistics",
    description="Counts by status, priority and tag, plus overdue and due-today totals.",
)
async def todo_stats() -> StatsResult:
    async with _session() as session:
        result = await service.stats(session)
    return StatsResult(today=_today(), **result.model_dump())


# ---------------------------------------------------------------------------
# Resources — browsable context, no side effects
# ---------------------------------------------------------------------------
@mcp.resource(
    "todos://open",
    name="Open todos",
    description="Every todo that is not yet done, in priority order.",
    mime_type="application/json",
)
async def open_todos_resource() -> str:
    filters = TodoFilters(include_done=False, limit=200)
    async with session_scope() as session:
        rows = await service.list_todos(session, filters)
    payload = TodoList(
        today=_today(),
        count=len(rows),
        total_matching=len(rows),
        todos=[TodoRead.model_validate(row) for row in rows],
    )
    return payload.model_dump_json(indent=2)


@mcp.resource(
    "todos://{todo_id}",
    name="Todo by id",
    description="A single todo as JSON.",
    mime_type="application/json",
)
async def todo_resource(todo_id: str) -> str:
    try:
        parsed = uuid.UUID(todo_id)
    except ValueError as exc:
        raise ResourceError(f"{todo_id!r} is not a valid todo id (expected a UUID).") from exc

    async with session_scope() as session:
        try:
            todo = await service.get_todo(session, parsed)
        except service.TodoNotFound as exc:
            raise ResourceError(str(exc)) from exc
    return TodoRead.model_validate(todo).model_dump_json(indent=2)


# ---------------------------------------------------------------------------
# Prompt — a one-click way to demo the connector
# ---------------------------------------------------------------------------
@mcp.prompt(
    title="Plan my day",
    description="Review the open todos and propose an order of attack for today.",
)
def plan_my_day(focus: str = "") -> str:
    focus_line = f"\nThe user wants to focus on: {focus}." if focus.strip() else ""
    return (
        "Call `todo_stats`, then `list_todos` with include_done=false.\n"
        "Using today's date from the response, produce a short plan:\n"
        "1. Anything overdue, flagged clearly.\n"
        "2. What is due today, in priority order.\n"
        "3. At most three suggestions of what to pull forward if there's slack.\n"
        "Keep it under 150 words and do not modify anything without being asked."
        f"{focus_line}"
    )
