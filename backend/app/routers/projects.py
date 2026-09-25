"""Projects. Every Member sees them all and can create one.

Renaming, re-keying, archiving, unarchiving and permanent deletion are for
Admins, and only here: no MCP tool does any of them.
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app import service
from app.auth import ContextDep, SessionDep
from app.schemas import ProjectCreate, ProjectRead, ProjectUpdate

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.get("", response_model=list[ProjectRead])
async def list_projects(session: SessionDep, ctx: ContextDep, archived: bool = False) -> list[ProjectRead]:
    """`?archived=true` for the Archived Projects instead."""
    return [ProjectRead.model_validate(p) for p in await service.list_projects(session, ctx, archived=archived)]


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
async def create_project(session: SessionDep, ctx: ContextDep, payload: ProjectCreate) -> ProjectRead:
    return ProjectRead.model_validate(await service.create_project(session, ctx, payload))


@router.patch("/{project}", response_model=ProjectRead)
async def update_project(session: SessionDep, ctx: ContextDep, project: str, payload: ProjectUpdate) -> ProjectRead:
    return ProjectRead.model_validate(await service.update_project(session, ctx, project, payload))


@router.post("/{project}/archive", response_model=ProjectRead)
async def archive_project(session: SessionDep, ctx: ContextDep, project: str) -> ProjectRead:
    return ProjectRead.model_validate(await service.archive_project(session, ctx, project))


@router.post("/{project}/unarchive", response_model=ProjectRead)
async def unarchive_project(session: SessionDep, ctx: ContextDep, project: str) -> ProjectRead:
    return ProjectRead.model_validate(await service.unarchive_project(session, ctx, project))


@router.delete("/{project}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(session: SessionDep, ctx: ContextDep, project: str) -> Response:
    await service.delete_project(session, ctx, project)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
