"""Invitations to the Workspace. Admins only, and web only: there is no MCP tool."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException, Response, status

from app import service
from app.auth import ContextDep, SessionDep
from app.context import EmailNotSent
from app.schemas import InvitationCreate, InvitationRead

router = APIRouter(prefix="/api/invitations", tags=["invitations"])


@router.get("", response_model=list[InvitationRead])
async def pending(session: SessionDep, ctx: ContextDep) -> list[InvitationRead]:
    rows = await service.pending_invitations(session, ctx)
    return [InvitationRead.model_validate(row) for row in rows]


@router.post("", response_model=InvitationRead, status_code=status.HTTP_201_CREATED)
async def invite(session: SessionDep, ctx: ContextDep, payload: InvitationCreate) -> InvitationRead:
    try:
        return InvitationRead.model_validate(await service.invite(session, ctx, payload))
    except EmailNotSent as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"The invitation is saved, but the email couldn't be sent ({exc}). Try inviting again.",
        ) from exc


@router.delete("/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke(session: SessionDep, ctx: ContextDep, invitation_id: uuid.UUID) -> Response:
    await service.revoke_invitation(session, ctx, invitation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
