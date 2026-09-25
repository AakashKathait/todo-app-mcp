"""Mentions, and telling Assignees when a blocker of their Task is resolved."""

from __future__ import annotations

import dataclasses
import uuid

import pytest

from app import service
from app.models import TaskStatus
from app.schemas import (
    CommentCreate,
    CommentUpdate,
    Identity,
    InvitationCreate,
    JoinRequest,
    ProjectCreate,
    TaskCreate,
    TaskUpdate,
)

S = TaskStatus


@pytest.fixture
def ctx(as_ana):
    return as_ana


@pytest.fixture
async def as_cy(session, ctx):
    await service.invite(session, ctx, InvitationCreate(email="cy@example.com"))
    cy = await service.join(
        session, ctx, Identity(auth_user_id=uuid.uuid4(), email="cy@example.com"), JoinRequest(display_name="Cy")
    )
    return dataclasses.replace(ctx, actor=cy)


def mention(who) -> str:
    """How a Mention is written in a Comment (the web app's picker and Claude write the same)."""
    return f"@[{who.actor.display_name}]({who.actor.id})"


async def _kinds(session, who) -> list[str]:
    return [n.kind.value for n in await service.list_notifications(session, who)]


async def test_mentioning_a_member_notifies_them(session, ctx, as_bo, as_cy):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Launch"))

    await service.add_comment(session, ctx, task.id, CommentCreate(body=f"{mention(as_bo)} can you take this?"))

    assert await _kinds(session, as_bo) == ["mentioned"]
    assert await _kinds(session, as_cy) == []
    assert await _kinds(session, ctx) == []


async def test_mentioning_yourself_notifies_nobody(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Launch"))

    await service.add_comment(session, ctx, task.id, CommentCreate(body=f"Note to self, {mention(ctx)}"))

    assert await _kinds(session, ctx) == []


async def test_mentions_of_deactivated_or_unknown_members_notify_nobody_and_are_fine(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Launch"))
    await service.deactivate(session, ctx, as_bo.actor.id)

    comment = await service.add_comment(
        session, ctx, task.id, CommentCreate(body=f"{mention(as_bo)} and @[Ghost]({uuid.uuid4()}), anyone?")
    )

    assert comment.body.startswith("@[Bo]")
    assert await _kinds(session, as_bo) == []


async def test_a_mentioned_assignee_is_told_once_and_other_assignees_hear_of_the_comment(session, ctx, as_bo, as_cy):
    task = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Launch", assignees=[as_bo.actor.id, as_cy.actor.id])
    )

    await service.add_comment(session, ctx, task.id, CommentCreate(body=f"{mention(as_bo)} please review."))

    assert await _kinds(session, as_bo) == ["mentioned", "assigned"]
    assert await _kinds(session, as_cy) == ["commented", "assigned"]


async def test_editing_a_comment_notifies_only_the_newly_mentioned(session, ctx, as_bo, as_cy):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Launch"))
    comment = await service.add_comment(session, ctx, task.id, CommentCreate(body=f"{mention(as_bo)} thoughts?"))

    await service.edit_comment(session, ctx, comment.id, CommentUpdate(body=f"{mention(as_bo)} {mention(as_cy)} thoughts?"))

    assert await _kinds(session, as_bo) == ["mentioned"]
    assert await _kinds(session, as_cy) == ["mentioned"]


@pytest.mark.parametrize("resolve", ["done", "cancelled", "archived", "project archived"])
async def test_a_blocker_becoming_closed_or_archived_notifies_the_blocked_tasks_assignees(session, ctx, as_bo, as_cy, resolve):
    await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))
    await service.create_task(session, ctx, TaskCreate(project="OPS", title="Design", assignees=[as_cy.actor.id]))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Build", assignees=[as_bo.actor.id, as_cy.actor.id]))
    await service.add_dependency(session, ctx, "WEB-1", blocked_by="OPS-1")
    # Only an Admin archives Projects: then Ana is the Actor, and Cy is told too.
    closer = ctx if resolve == "project archived" else as_cy

    if resolve == "archived":
        await service.archive_task(session, closer, "OPS-1")
    elif resolve == "project archived":
        await service.archive_project(session, closer, "OPS")
    else:
        await service.update_task(session, closer, "OPS-1", TaskUpdate(status=S(resolve)))

    bos = await service.list_notifications(session, as_bo)
    assert [(n.kind.value, n.task.identifier) for n in bos][:1] == [("blocker_cleared", "WEB-1")]
    assert ("blocker_cleared" in await _kinds(session, as_cy)) == (closer is ctx)


async def test_a_closed_blocked_task_isnt_told_about_its_blockers(session, ctx, as_bo):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Design"))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Build", assignees=[as_bo.actor.id]))
    await service.add_dependency(session, ctx, "WEB-2", blocked_by="WEB-1")
    await service.update_task(session, ctx, "WEB-2", TaskUpdate(status=S.cancelled))

    await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=S.done))

    assert "blocker_cleared" not in await _kinds(session, as_bo)
