"""REST API consumed by the Next.js frontend."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app import service
from app.db import get_session
from app.models import TodoPriority, TodoStatus
from app.schemas import TodoCreate, TodoFilters, TodoRead, TodoStats, TodoUpdate

router = APIRouter(prefix="/api/todos", tags=["todos"])

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def _filters(
    status_: Annotated[TodoStatus | None, Query(alias="status")] = None,
    priority: TodoPriority | None = None,
    tag: str | None = None,
    search: str | None = None,
    due_before: dt.date | None = None,
    include_done: bool = True,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TodoFilters:
    return TodoFilters(
        status=status_,
        priority=priority,
        tag=tag,
        search=search,
        due_before=due_before,
        include_done=include_done,
        limit=limit,
        offset=offset,
    )


@router.get("", response_model=list[TodoRead])
async def list_todos(
    session: SessionDep,
    filters: Annotated[TodoFilters, Depends(_filters)],
    response: Response,
) -> list[TodoRead]:
    total = await service.count_todos(session, filters)
    response.headers["X-Total-Count"] = str(total)
    rows = await service.list_todos(session, filters)
    return [TodoRead.model_validate(row) for row in rows]


@router.get("/stats", response_model=TodoStats)
async def todo_stats(session: SessionDep) -> TodoStats:
    return await service.stats(session)


@router.get("/{todo_id}", response_model=TodoRead)
async def get_todo(session: SessionDep, todo_id: uuid.UUID) -> TodoRead:
    try:
        return TodoRead.model_validate(await service.get_todo(session, todo_id))
    except service.TodoNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.post("", response_model=TodoRead, status_code=status.HTTP_201_CREATED)
async def create_todo(session: SessionDep, payload: TodoCreate) -> TodoRead:
    return TodoRead.model_validate(await service.create_todo(session, payload))


@router.patch("/{todo_id}", response_model=TodoRead)
async def update_todo(session: SessionDep, todo_id: uuid.UUID, payload: TodoUpdate) -> TodoRead:
    try:
        return TodoRead.model_validate(await service.update_todo(session, todo_id, payload))
    except service.TodoNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc


@router.delete("/{todo_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_todo(session: SessionDep, todo_id: uuid.UUID) -> Response:
    try:
        await service.delete_todo(session, todo_id)
    except service.TodoNotFound as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
