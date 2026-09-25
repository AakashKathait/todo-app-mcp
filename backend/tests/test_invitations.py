"""Invitations: the only way into the Workspace after the first Admin."""

from __future__ import annotations

import uuid

import pytest

from app import service
from app.context import Source, make_context
from app.models import MemberRole
from app.schemas import Identity, InvitationCreate, JoinRequest


def _identity(email: str) -> Identity:
    return Identity(auth_user_id=uuid.uuid4(), email=email)


async def _admin(session, ctx):
    admin = await service.join(session, ctx, _identity("ana@example.com"), JoinRequest(display_name="Ana"))
    return make_context(Source.web, actor=admin)


async def test_an_admin_invites_someone_by_email_and_they_are_emailed(session, ctx, mailer):
    as_admin = await _admin(session, ctx)

    invitation = await service.invite(session, as_admin, InvitationCreate(email="Bo@Example.com"))

    assert invitation.email == "bo@example.com"
    assert [i.email for i in await service.pending_invitations(session, as_admin)] == ["bo@example.com"]
    assert mailer.invited == ["bo@example.com"]


async def test_accepting_an_invitation_makes_a_member(session, ctx):
    as_admin = await _admin(session, ctx)
    await service.invite(session, as_admin, InvitationCreate(email="bo@example.com"))

    bo = await service.join(session, ctx, _identity("BO@example.com"), JoinRequest(display_name="Bo"))

    assert bo.role is MemberRole.member
    assert await service.pending_invitations(session, as_admin) == []


async def test_a_revoked_invitation_cannot_be_used(session, ctx):
    as_admin = await _admin(session, ctx)
    invitation = await service.invite(session, as_admin, InvitationCreate(email="bo@example.com"))

    await service.revoke_invitation(session, as_admin, invitation.id)

    assert await service.pending_invitations(session, as_admin) == []
    with pytest.raises(service.NotInvited):
        await service.join(session, ctx, _identity("bo@example.com"), JoinRequest(display_name="Bo"))


async def test_an_invitation_is_used_up_once_accepted(session, ctx):
    as_admin = await _admin(session, ctx)
    await service.invite(session, as_admin, InvitationCreate(email="bo@example.com"))
    await service.join(session, ctx, _identity("bo@example.com"), JoinRequest(display_name="Bo"))

    # A second login for the same address (e.g. a new Supabase account) gets nothing.
    with pytest.raises(service.NotInvited):
        await service.join(session, ctx, _identity("bo@example.com"), JoinRequest(display_name="Bo again"))


async def test_inviting_the_same_address_twice_keeps_one_invitation_and_emails_again(session, ctx, mailer):
    as_admin = await _admin(session, ctx)

    first = await service.invite(session, as_admin, InvitationCreate(email="bo@example.com"))
    second = await service.invite(session, as_admin, InvitationCreate(email="bo@example.com"))

    assert second.id == first.id
    assert mailer.invited == ["bo@example.com", "bo@example.com"]


async def test_inviting_an_existing_member_is_refused(session, ctx):
    as_admin = await _admin(session, ctx)

    with pytest.raises(service.AlreadyAMember):
        await service.invite(session, as_admin, InvitationCreate(email="ana@example.com"))


async def test_only_admins_manage_invitations(session, ctx):
    as_admin = await _admin(session, ctx)
    invitation = await service.invite(session, as_admin, InvitationCreate(email="bo@example.com"))
    bo = await service.join(session, ctx, _identity("bo@example.com"), JoinRequest(display_name="Bo"))
    as_bo = make_context(Source.web, actor=bo)

    with pytest.raises(service.NotPermitted):
        await service.invite(session, as_bo, InvitationCreate(email="cy@example.com"))
    with pytest.raises(service.NotPermitted):
        await service.pending_invitations(session, as_bo)
    with pytest.raises(service.NotPermitted):
        await service.revoke_invitation(session, as_bo, invitation.id)
