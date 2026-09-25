"""REST API consumed by the Next.js frontend."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status

from app import service
from app.auth import ContextDep, SessionDep
from app.models import TaskPriority, TaskStatus
from app.schemas import (
    ActivityRead,
    ChecklistUpdate,
    CommentCreate,
    CommentRead,
    DependencyChange,
    TaskCreate,
    TaskFilters,
    TaskRead,
    TaskStats,
    TaskUpdate,
    TaskUpdated,
)

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

# Wherever a path names a Task, its Task identifier (WEB-42) or its id works.
# Refusals from the service become 404/403/409 in one place (app.main).


def _filters(
    project: str | None = None,
    status_: Annotated[TaskStatus | None, Query(alias="status")] = None,
    priority: TaskPriority | None = None,
    assignee: uuid.UUID | None = None,
    blocked: bool | None = None,
    tag: str | None = None,
    search: str | None = None,
    due_before: dt.date | None = None,
    archived: Literal["false", "true", "any"] = "false",
    closed: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TaskFilters:
    return TaskFilters(
        project=project,
        status=status_,
        priority=priority,
        assignee=assignee,
        blocked=blocked,
        tag=tag,
        search=search,
        due_before=due_before,
        archived={"false": False, "true": True, "any": None}[archived],
        closed=closed,
        limit=limit,
        offset=offset,
    )


@router.get("", response_model=list[TaskRead])
async def list_tasks(
    session: SessionDep,
    ctx: ContextDep,
    filters: Annotated[TaskFilters, Depends(_filters)],
    response: Response,
) -> list[TaskRead]:
    total = await service.count_tasks(session, ctx, filters)
    rows = await service.list_tasks(session, ctx, filters)
    response.headers["X-Total-Count"] = str(total)
    return [TaskRead.model_validate(row) for row in rows]


@router.get("/stats", response_model=TaskStats)
async def task_stats(session: SessionDep, ctx: ContextDep, project: str | None = None) -> TaskStats:
    """For the whole Workspace, or `?project=WEB` for one Project."""
    return await service.stats(session, ctx, project)


@router.get("/{task}", response_model=TaskRead)
async def get_task(session: SessionDep, ctx: ContextDep, task: str) -> TaskRead:
    return TaskRead.model_validate(await service.get_task(session, ctx, task))


@router.get("/{task}/activity", response_model=list[ActivityRead])
async def task_activity(session: SessionDep, ctx: ContextDep, task: str) -> list[ActivityRead]:
    return [ActivityRead.model_validate(e) for e in await service.task_activity(session, ctx, task)]


@router.post("/{task}/comments", response_model=CommentRead, status_code=status.HTTP_201_CREATED)
async def add_comment(session: SessionDep, ctx: ContextDep, task: str, payload: CommentCreate) -> CommentRead:
    return CommentRead.model_validate(await service.add_comment(session, ctx, task, payload))


@router.post("", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
async def create_task(session: SessionDep, ctx: ContextDep, payload: TaskCreate) -> TaskRead:
    return TaskRead.model_validate(await service.create_task(session, ctx, payload))


@router.patch("/{task}", response_model=TaskUpdated)
async def update_task(session: SessionDep, ctx: ContextDep, task: str, payload: TaskUpdate) -> TaskUpdated:
    return TaskUpdated.model_validate(await service.update_task(session, ctx, task, payload))


@router.post("/{task}/checklist", response_model=TaskRead)
async def set_checklist(session: SessionDep, ctx: ContextDep, task: str, payload: ChecklistUpdate) -> TaskRead:
    """Several Checklist changes, applied in order, all or none."""
    return TaskRead.model_validate(await service.set_checklist(session, ctx, task, payload.changes))


@router.post("/checklist/{item_id}/promote", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
async def promote_checklist_item(session: SessionDep, ctx: ContextDep, item_id: uuid.UUID) -> TaskRead:
    """Turn a Checklist item into a Subtask with its text. Returns the Subtask."""
    return TaskRead.model_validate(await service.promote_checklist_item(session, ctx, item_id))


@router.post("/{task}/blockers", response_model=TaskRead)
async def add_dependency(session: SessionDep, ctx: ContextDep, task: str, payload: DependencyChange) -> TaskRead:
    return TaskRead.model_validate(await service.add_dependency(session, ctx, task, blocked_by=payload.blocked_by))


@router.delete("/{task}/blockers/{blocker}", response_model=TaskRead)
async def remove_dependency(session: SessionDep, ctx: ContextDep, task: str, blocker: str) -> TaskRead:
    return TaskRead.model_validate(await service.remove_dependency(session, ctx, task, blocked_by=blocker))


@router.post("/{task}/archive", response_model=TaskRead)
async def archive_task(session: SessionDep, ctx: ContextDep, task: str) -> TaskRead:
    return TaskRead.model_validate(await service.archive_task(session, ctx, task))


@router.post("/{task}/unarchive", response_model=TaskRead)
async def unarchive_task(session: SessionDep, ctx: ContextDep, task: str) -> TaskRead:
    return TaskRead.model_validate(await service.unarchive_task(session, ctx, task))


@router.delete("/{task}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(session: SessionDep, ctx: ContextDep, task: str) -> Response:
    await service.delete_task(session, ctx, task)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
