"""Admins manage roles and deactivate people who leave; the Workspace never loses its last Admin."""

from __future__ import annotations

import uuid

import pytest

from app import service
from app.context import Source, make_context
from app.models import MemberRole
from app.schemas import Identity, InvitationCreate, JoinRequest


def _identity(email: str) -> Identity:
    return Identity(auth_user_id=uuid.uuid4(), email=email)


async def _team(session, ctx):
    """Ana (the first Admin) and Bo (an invited Member)."""
    ana = await service.join(session, ctx, _identity("ana@example.com"), JoinRequest(display_name="Ana"))
    await service.invite(session, make_context(Source.web, actor=ana), InvitationCreate(email="bo@example.com"))
    bo_identity = _identity("bo@example.com")
    bo = await service.join(session, ctx, bo_identity, JoinRequest(display_name="Bo"))
    return ana, bo, bo_identity


async def test_an_admin_can_promote_and_demote(session, ctx):
    ana, bo, _ = await _team(session, ctx)
    as_ana = make_context(Source.web, actor=ana)

    promoted = await service.set_role(session, as_ana, bo.id, MemberRole.admin)
    assert promoted.role is MemberRole.admin

    demoted = await service.set_role(session, as_ana, bo.id, MemberRole.member)
    assert demoted.role is MemberRole.member


async def test_a_member_cannot_change_roles_or_deactivate(session, ctx):
    ana, bo, _ = await _team(session, ctx)
    as_bo = make_context(Source.web, actor=bo)

    with pytest.raises(service.NotPermitted):
        await service.set_role(session, as_bo, bo.id, MemberRole.admin)
    with pytest.raises(service.NotPermitted):
        await service.deactivate(session, as_bo, ana.id)


async def test_the_last_active_admin_cannot_be_demoted_or_deactivated(session, ctx):
    ana, _, _ = await _team(session, ctx)
    as_ana = make_context(Source.web, actor=ana)

    with pytest.raises(service.LastAdmin):
        await service.set_role(session, as_ana, ana.id, MemberRole.member)
    with pytest.raises(service.LastAdmin):
        await service.deactivate(session, as_ana, ana.id)


async def test_with_a_second_admin_the_first_can_step_down(session, ctx):
    ana, bo, _ = await _team(session, ctx)
    as_ana = make_context(Source.web, actor=ana)
    await service.set_role(session, as_ana, bo.id, MemberRole.admin)

    stepped_down = await service.set_role(session, as_ana, ana.id, MemberRole.member)

    assert stepped_down.role is MemberRole.member


async def test_a_deactivated_admin_does_not_count_as_the_remaining_admin(session, ctx):
    ana, bo, _ = await _team(session, ctx)
    as_ana = make_context(Source.web, actor=ana)
    await service.set_role(session, as_ana, bo.id, MemberRole.admin)
    await service.deactivate(session, as_ana, bo.id)

    with pytest.raises(service.LastAdmin):
        await service.set_role(session, as_ana, ana.id, MemberRole.member)


async def test_a_deactivated_member_can_no_longer_sign_in_but_is_still_listed(session, ctx, clock):
    ana, bo, bo_identity = await _team(session, ctx)
    as_ana = make_context(Source.web, actor=ana)

    await service.deactivate(session, as_ana, bo.id)

    with pytest.raises(service.NotAMember, match="deactivated"):
        await service.member_for(session, ctx, bo_identity.auth_user_id)
    listed = {m.display_name: m.deactivated_at for m in await service.list_members(session, as_ana)}
    assert listed == {"Ana": None, "Bo": clock.now()}


async def test_a_deactivated_member_cannot_be_promoted(session, ctx):
    ana, bo, _ = await _team(session, ctx)
    as_ana = make_context(Source.web, actor=ana)
    await service.deactivate(session, as_ana, bo.id)

    with pytest.raises(service.NotPermitted, match="deactivated"):
        await service.set_role(session, as_ana, bo.id, MemberRole.admin)


async def test_changing_someone_unknown_is_not_found(session, ctx):
    ana, _, _ = await _team(session, ctx)

    with pytest.raises(service.MemberNotFound):
        await service.deactivate(session, make_context(Source.web, actor=ana), uuid.uuid4())
