"""Editing and deleting Comments. Only a Comment's author can do either."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Response, status

from app import service
from app.auth import ContextDep, SessionDep
from app.schemas import CommentRead, CommentUpdate

router = APIRouter(prefix="/api/comments", tags=["comments"])


@router.patch("/{comment_id}", response_model=CommentRead)
async def edit_comment(
    session: SessionDep, ctx: ContextDep, comment_id: uuid.UUID, payload: CommentUpdate
) -> CommentRead:
    return CommentRead.model_validate(await service.edit_comment(session, ctx, comment_id, payload))


@router.delete("/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(session: SessionDep, ctx: ContextDep, comment_id: uuid.UUID) -> Response:
    await service.delete_comment(session, ctx, comment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
