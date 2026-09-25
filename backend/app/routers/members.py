"""The Workspace's Members. Anyone can list them; only Admins change roles or deactivate.

Web only: no MCP tool changes roles or deactivates anyone.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from app import service
from app.auth import ContextDep, SessionDep
from app.schemas import MemberRead, RoleUpdate

router = APIRouter(prefix="/api/members", tags=["members"])


@router.get("", response_model=list[MemberRead])
async def list_members(session: SessionDep, ctx: ContextDep, active: bool = False) -> list[MemberRead]:
    """`?active=true` for just the Members who can act and be assigned."""
    return [MemberRead.model_validate(m) for m in await service.list_members(session, ctx, active_only=active)]


@router.patch("/{member_id}", response_model=MemberRead)
async def set_role(session: SessionDep, ctx: ContextDep, member_id: uuid.UUID, payload: RoleUpdate) -> MemberRead:
    return MemberRead.model_validate(await service.set_role(session, ctx, member_id, payload.role))


@router.post("/{member_id}/deactivate", response_model=MemberRead)
async def deactivate(session: SessionDep, ctx: ContextDep, member_id: uuid.UUID) -> MemberRead:
    return MemberRead.model_validate(await service.deactivate(session, ctx, member_id))
