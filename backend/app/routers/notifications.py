"""The signed-in Member's own Notifications. Web only: in-app, never email."""

from __future__ import annotations

from fastapi import APIRouter

from app import service
from app.auth import ContextDep, SessionDep
from app.schemas import MarkRead, NotificationRead, UnreadCount

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("", response_model=list[NotificationRead])
async def list_notifications(session: SessionDep, ctx: ContextDep, unread: bool = False) -> list[NotificationRead]:
    rows = await service.list_notifications(session, ctx, unread_only=unread)
    return [NotificationRead.model_validate(row) for row in rows]


@router.get("/unread-count", response_model=UnreadCount)
async def unread_count(session: SessionDep, ctx: ContextDep) -> UnreadCount:
    return UnreadCount(unread=await service.unread_notification_count(session, ctx))


@router.post("/read", response_model=UnreadCount)
async def mark_read(session: SessionDep, ctx: ContextDep, payload: MarkRead) -> UnreadCount:
    await service.mark_notifications_read(session, ctx, payload.ids)
    return UnreadCount(unread=await service.unread_notification_count(session, ctx))
