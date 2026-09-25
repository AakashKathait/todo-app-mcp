"""Notifications: telling Members when something on a Task needs their attention."""

from __future__ import annotations

import dataclasses
import uuid

import pytest

from app import service
from app.context import Source
from app.models import NotificationKind, TaskStatus
from app.schemas import CommentCreate, Identity, InvitationCreate, JoinRequest, TaskCreate, TaskUpdate


@pytest.fixture
def ctx(as_ana):
    return as_ana


async def _join(session, ctx, name: str):
    email = f"{name.lower()}@example.com"
    await service.invite(session, ctx, InvitationCreate(email=email))
    member = await service.join(
        session, ctx, Identity(auth_user_id=uuid.uuid4(), email=email), JoinRequest(display_name=name)
    )
    return dataclasses.replace(ctx, actor=member)


@pytest.fixture
async def as_cy(session, ctx):
    return await _join(session, ctx, "Cy")


async def _notifications_of(session, who) -> list[tuple[str, str]]:
    """Newest first, as (kind, task identifier)."""
    return [(n.kind.value, n.task.identifier) for n in await service.list_notifications(session, who)]


async def test_being_made_an_assignee_notifies_you_but_not_whoever_did_it(session, ctx, as_bo, as_cy):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Review"))

    await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[ctx.actor.id, as_bo.actor.id]))

    assert await _notifications_of(session, as_bo) == [("assigned", "WEB-1")]
    assert await _notifications_of(session, ctx) == []
    assert await _notifications_of(session, as_cy) == []


async def test_being_assigned_when_a_task_is_created_notifies_you(session, ctx, as_bo):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Review", assignees=[as_bo.actor.id]))

    assert await _notifications_of(session, as_bo) == [("assigned", "WEB-1")]


async def test_staying_an_assignee_is_not_news(session, ctx, as_bo, as_cy):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Review", assignees=[as_bo.actor.id]))

    await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[as_bo.actor.id, as_cy.actor.id]))

    assert await _notifications_of(session, as_bo) == [("assigned", "WEB-1")]
    assert await _notifications_of(session, as_cy) == [("assigned", "WEB-1")]


async def test_a_comment_notifies_the_tasks_assignees_except_its_author(session, ctx, as_bo, as_cy):
    task = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Review", assignees=[ctx.actor.id, as_bo.actor.id])
    )

    await service.add_comment(session, as_bo, task.id, CommentCreate(body="Done my part."))

    assert await _notifications_of(session, ctx) == [("commented", "WEB-1")]
    assert await _notifications_of(session, as_bo) == [("assigned", "WEB-1")]  # only the assignment Ana made
    assert await _notifications_of(session, as_cy) == []  # not an Assignee


async def test_a_status_change_notifies_the_tasks_assignees_except_whoever_changed_it(session, ctx, as_bo):
    task = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Review", assignees=[ctx.actor.id, as_bo.actor.id])
    )

    await service.update_task(session, ctx, task.id, TaskUpdate(status=TaskStatus.in_review))

    assert await _notifications_of(session, as_bo) == [("status_changed", "WEB-1"), ("assigned", "WEB-1")]
    assert await _notifications_of(session, ctx) == []


async def test_other_changes_notify_nobody(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Review", assignees=[as_bo.actor.id]))

    await service.update_task(session, ctx, task.id, TaskUpdate(title="Review the copy", status=TaskStatus.todo))

    assert await _notifications_of(session, as_bo) == [("assigned", "WEB-1")]


async def test_a_change_claude_made_for_a_member_doesnt_notify_that_member(session, ctx, as_bo):
    task = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Review", assignees=[ctx.actor.id, as_bo.actor.id])
    )
    ana_through_claude = dataclasses.replace(ctx, source=Source.claude)

    await service.add_comment(session, ana_through_claude, task.id, CommentCreate(body="Summary."))
    await service.update_task(session, ana_through_claude, task.id, TaskUpdate(status=TaskStatus.done))

    assert await _notifications_of(session, ctx) == []
    assert [kind for kind, _ in await _notifications_of(session, as_bo)] == ["status_changed", "commented", "assigned"]


async def test_deactivated_members_get_no_notifications(session, ctx, as_bo):
    task = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Shipped", status=TaskStatus.done, assignees=[as_bo.actor.id])
    )
    await service.deactivate(session, ctx, as_bo.actor.id)  # a Closed Task keeps Bo as Assignee

    await service.add_comment(session, ctx, task.id, CommentCreate(body="Nice work, Bo."))
    await service.update_task(session, ctx, task.id, TaskUpdate(status=TaskStatus.todo))

    assert await _notifications_of(session, as_bo) == [("assigned", "WEB-1")]


async def test_each_notification_points_at_the_activity_entry_that_caused_it(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Review", assignees=[as_bo.actor.id]))
    await service.add_comment(session, ctx, task.id, CommentCreate(body="Over to you."))

    latest = (await service.list_notifications(session, as_bo))[0]

    assert latest.kind is NotificationKind.commented
    assert (latest.activity.actor.display_name, latest.activity.comment.body) == ("Ana", "Over to you.")
    assert latest.activity.id == (await service.task_activity(session, ctx, task.id))[0].id


async def test_notifications_can_be_marked_read_one_by_one_or_all_at_once(session, ctx, as_bo):
    for title in ("One", "Two", "Three"):
        await service.create_task(session, ctx, TaskCreate(project="WEB", title=title, assignees=[as_bo.actor.id]))
    newest, *older = await service.list_notifications(session, as_bo)
    assert await service.unread_notification_count(session, as_bo) == 3

    await service.mark_notifications_read(session, as_bo, [newest.id])
    assert await service.unread_notification_count(session, as_bo) == 2
    assert [n.task.identifier for n in await service.list_notifications(session, as_bo, unread_only=True)] == [
        "WEB-2",
        "WEB-1",
    ]

    await service.mark_notifications_read(session, as_bo)
    assert await service.unread_notification_count(session, as_bo) == 0


async def test_nobody_can_mark_someone_elses_notifications_read(session, ctx, as_bo):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="One", assignees=[as_bo.actor.id]))
    bos = await service.list_notifications(session, as_bo)

    await service.mark_notifications_read(session, ctx, [n.id for n in bos])

    assert await service.unread_notification_count(session, as_bo) == 1
