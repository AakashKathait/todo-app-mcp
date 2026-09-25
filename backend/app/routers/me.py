"""The signed-in person: joining the Workspace, and their own profile."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app import service
from app.auth import ContextDep, IdentityDep, MemberDep, SessionDep
from app.context import Source, make_context
from app.schemas import JoinRequest, MemberRead, MyTasksRead, ProfileUpdate

router = APIRouter(prefix="/api/me", tags=["me"])


@router.post("/join", response_model=MemberRead)
async def join(session: SessionDep, identity: IdentityDep, payload: JoinRequest) -> MemberRead:
    """Become a Member: the first person to sign up becomes the Admin.

    Safe to call on every sign-in — someone who is already a Member gets their
    Member back, unchanged.
    """
    try:
        member = await service.join(session, make_context(Source.web), identity, payload)
    except (service.NotInvited, service.NotAMember) as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    return MemberRead.model_validate(member)


@router.get("", response_model=MemberRead)
async def me(member: MemberDep) -> MemberRead:
    return MemberRead.model_validate(member)


@router.patch("", response_model=MemberRead)
async def update_me(session: SessionDep, ctx: ContextDep, payload: ProfileUpdate) -> MemberRead:
    return MemberRead.model_validate(await service.update_profile(session, ctx, payload))


@router.get("/tasks", response_model=MyTasksRead)
async def my_tasks(session: SessionDep, ctx: ContextDep) -> MyTasksRead:
    """The signed-in Member's My tasks, grouped by when they're due."""
    return MyTasksRead.model_validate(await service.my_tasks(session, ctx), from_attributes=True)
