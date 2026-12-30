"""Joining the Workspace, and Members' own profiles."""

from __future__ import annotations

import datetime as dt
import uuid

import pytest
from pydantic import ValidationError

from app import service
from app.config import get_settings
from app.context import Source, make_context
from app.models import MemberRole, Workspace
from app.schemas import (
    Identity,
    InvitationCreate,
    JoinRequest,
    ProfileUpdate,
    ProjectCreate,
    TaskCreate,
)


def _identity(email: str) -> Identity:
    return Identity(auth_user_id=uuid.uuid4(), email=email)


async def test_the_first_person_to_join_becomes_the_admin(session, ctx):
    member = await service.join(
        session, ctx, _identity("ana@example.com"), JoinRequest(display_name="Ana", timezone="Asia/Kolkata")
    )

    assert member.role is MemberRole.admin
    assert (member.display_name, member.email, member.timezone) == ("Ana", "ana@example.com", "Asia/Kolkata")


@pytest.mark.parametrize("seeded", [False, True])
async def test_only_the_reserved_email_can_claim_the_first_admin(session, ctx, monkeypatch, seeded):
    monkeypatch.setattr(get_settings(), "bootstrap_admin_email", " Ana@Example.com ")
    if seeded:
        session.add(Workspace())
        await session.commit()
    with pytest.raises(service.NotInvited):
        await service.join(session, ctx, _identity("bo@example.com"), JoinRequest(display_name="Bo"))

    owner = await service.join(session, ctx, _identity("ana@example.com"), JoinRequest(display_name="Ana"))
    assert owner.role is MemberRole.admin


async def test_admin_reservation_still_allows_invitations_and_returning_members(session, ctx, as_ana, monkeypatch):
    monkeypatch.setattr(get_settings(), "bootstrap_admin_email", "ana@example.com")
    await service.invite(session, as_ana, InvitationCreate(email="bo@example.com"))
    identity = _identity("bo@example.com")
    request = JoinRequest(display_name="Bo")
    member = await service.join(session, ctx, identity, request)
    assert member.role is MemberRole.member
    assert (await service.join(session, ctx, identity, request)).id == member.id


async def test_the_first_to_join_a_seeded_workspace_still_becomes_the_admin(session, ctx):
    # The demo seed creates the Workspace (with a Project) before anyone signs up.
    session.add(Workspace())
    await session.commit()

    member = await service.join(session, ctx, _identity("ana@example.com"), JoinRequest(display_name="Ana"))
    with pytest.raises(service.NotInvited):
        await service.join(session, ctx, _identity("bo@example.com"), JoinRequest(display_name="Bo"))

    assert member.role is MemberRole.admin


async def test_joining_again_returns_the_same_member(session, ctx):
    ana = _identity("ana@example.com")
    first = await service.join(session, ctx, ana, JoinRequest(display_name="Ana"))

    again = await service.join(session, ctx, ana, JoinRequest(display_name="Someone else", timezone="Europe/Paris"))

    assert again.id == first.id
    assert (again.display_name, again.timezone) == ("Ana", "UTC")


async def test_once_the_workspace_exists_nobody_else_can_join_without_an_invitation(session, ctx):
    await service.join(session, ctx, _identity("ana@example.com"), JoinRequest(display_name="Ana"))

    with pytest.raises(service.NotInvited):
        await service.join(session, ctx, _identity("bo@example.com"), JoinRequest(display_name="Bo"))


async def test_a_signed_in_member_is_found_by_their_auth_user(session, ctx):
    ana = _identity("ana@example.com")
    joined = await service.join(session, ctx, ana, JoinRequest(display_name="Ana"))

    found = await service.member_for(session, ctx, ana.auth_user_id)

    assert found.id == joined.id


async def test_someone_who_never_joined_is_not_a_member(session, ctx):
    with pytest.raises(service.NotAMember):
        await service.member_for(session, ctx, uuid.uuid4())


async def test_the_actors_timezone_decides_what_today_is(session, ctx, clock):
    ana = await service.join(
        session, ctx, _identity("ana@example.com"), JoinRequest(display_name="Ana", timezone="Asia/Kolkata")
    )
    # 20:00 UTC on 4 March is already 5 March in Kolkata.
    clock.current = dt.datetime(2026, 3, 4, 20, 0, tzinfo=dt.UTC)
    as_ana = make_context(Source.web, actor=ana)
    await service.create_project(session, as_ana, ProjectCreate(name="Website", key="WEB"))
    await service.create_task(session, as_ana, TaskCreate(project="WEB", title="Due the 4th", due_date=dt.date(2026, 3, 4)))

    in_kolkata = await service.stats(session, as_ana)
    ana.timezone = "UTC"
    in_utc = await service.stats(session, make_context(Source.web, actor=ana))

    assert as_ana.actor == ana
    assert (in_kolkata.overdue, in_kolkata.due_today) == (1, 0)
    assert (in_utc.overdue, in_utc.due_today) == (0, 1)


async def test_a_member_can_change_their_display_name_and_timezone(session, ctx):
    ana = _identity("ana@example.com")
    joined = await service.join(session, ctx, ana, JoinRequest(display_name="Ana"))

    await service.update_profile(
        session, make_context(Source.web, actor=joined), ProfileUpdate(display_name="Ana P", timezone="Europe/Paris")
    )

    member = await service.member_for(session, ctx, ana.auth_user_id)
    assert (member.display_name, member.timezone) == ("Ana P", "Europe/Paris")


def test_an_unknown_timezone_is_refused():
    with pytest.raises(ValidationError, match="not a known timezone"):
        ProfileUpdate(timezone="Mars/Olympus_Mons")
