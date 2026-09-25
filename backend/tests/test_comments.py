"""Comments: Members discuss work on the Task itself, in its Activity."""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid

import pytest
from pydantic import ValidationError

from app import service
from app.context import Source
from app.models import ActivityKind
from app.schemas import CommentCreate, CommentUpdate, TaskCreate, TaskUpdate


@pytest.fixture
def ctx(as_ana):
    return as_ana


@pytest.fixture
async def task(session, ctx):
    return await service.create_task(session, ctx, TaskCreate(project="WEB", title="Pick a venue"))


async def _comments(session, ctx, task_ref) -> list[tuple]:
    """Oldest first, as (author, source, body, edited, deleted)."""
    return [
        (e.actor.display_name, e.source.value, e.comment.body, e.comment.edited_at is not None, e.comment.deleted_at is not None)
        for e in reversed(await service.task_activity(session, ctx, task_ref))
        if e.kind is ActivityKind.commented
    ]


async def test_a_comment_appears_in_the_tasks_activity_with_its_actor_and_source(session, ctx, task, clock):
    comment = await service.add_comment(session, ctx, "WEB-1", CommentCreate(body="The **hall** is free on Friday."))

    activity = await service.task_activity(session, ctx, task.id)

    assert (activity[0].kind, activity[0].comment.id, activity[0].created_at) == (ActivityKind.commented, comment.id, clock.now())
    assert await _comments(session, ctx, task.id) == [("Ana", "web", "The **hall** is free on Friday.", False, False)]


async def test_a_comment_posted_through_claude_is_marked_as_coming_from_claude(session, ctx, task):
    through_claude = dataclasses.replace(ctx, source=Source.claude)

    await service.add_comment(session, through_claude, task.id, CommentCreate(body="Summarised the thread."))

    assert await _comments(session, ctx, task.id) == [("Ana", "claude", "Summarised the thread.", False, False)]


async def test_the_author_can_edit_their_comment_which_is_then_marked_edited(session, ctx, task, clock):
    comment = await service.add_comment(session, ctx, task.id, CommentCreate(body="Friday"))
    clock.current += dt.timedelta(minutes=3)

    edited = await service.edit_comment(session, ctx, comment.id, CommentUpdate(body="Saturday, actually"))

    assert (edited.body, edited.edited_at) == ("Saturday, actually", clock.now())
    assert await _comments(session, ctx, task.id) == [("Ana", "web", "Saturday, actually", True, False)]


async def test_saving_the_same_text_is_not_an_edit(session, ctx, task):
    comment = await service.add_comment(session, ctx, task.id, CommentCreate(body="Friday"))

    unchanged = await service.edit_comment(session, ctx, comment.id, CommentUpdate(body="Friday"))

    assert unchanged.edited_at is None


async def test_deleting_a_comment_erases_its_text_and_leaves_an_entry(session, ctx, task):
    comment = await service.add_comment(session, ctx, task.id, CommentCreate(body="Wrong thread, sorry"))

    await service.delete_comment(session, ctx, comment.id)

    assert await _comments(session, ctx, task.id) == [("Ana", "web", None, False, True)]


async def test_nobody_else_can_edit_or_delete_a_comment_not_even_an_admin(session, ctx, task, as_bo):
    # Ana is the Workspace's Admin; the Comment is Bo's.
    comment = await service.add_comment(session, as_bo, task.id, CommentCreate(body="Bo's view"))

    with pytest.raises(service.NotPermitted, match="author"):
        await service.edit_comment(session, ctx, comment.id, CommentUpdate(body="Ana's view"))
    with pytest.raises(service.NotPermitted, match="author"):
        await service.delete_comment(session, ctx, comment.id)

    assert await _comments(session, ctx, task.id) == [("Bo", "web", "Bo's view", False, False)]


async def test_a_deleted_comment_cannot_be_edited(session, ctx, task):
    comment = await service.add_comment(session, ctx, task.id, CommentCreate(body="Gone soon"))
    await service.delete_comment(session, ctx, comment.id)

    with pytest.raises(service.RuleViolated, match="deleted"):
        await service.edit_comment(session, ctx, comment.id, CommentUpdate(body="Back again"))


async def test_an_unknown_comment_is_not_found(session, ctx):
    with pytest.raises(service.CommentNotFound):
        await service.edit_comment(session, ctx, uuid.uuid4(), CommentUpdate(body="Hello?"))


def test_a_comment_needs_some_text():
    with pytest.raises(ValidationError):
        CommentCreate(body="   ")


async def test_comments_sit_in_time_order_among_other_changes_and_never_merge(session, ctx, task):
    await service.update_task(session, ctx, task.id, TaskUpdate(title="Pick a venue for the offsite"))
    await service.add_comment(session, ctx, task.id, CommentCreate(body="Asked three places."))
    await service.update_task(session, ctx, task.id, TaskUpdate(title="Book the venue"))

    kinds = [(e.kind.value, e.field) for e in reversed(await service.task_activity(session, ctx, task.id))]
    assert kinds == [("created", None), ("changed", "title"), ("commented", None), ("changed", "title")]


async def test_commenting_editing_and_deleting_announce_the_task(session, ctx, task, publisher):
    publisher.clear()

    comment = await service.add_comment(session, ctx, task.id, CommentCreate(body="One"))
    await service.edit_comment(session, ctx, comment.id, CommentUpdate(body="Two"))
    await service.delete_comment(session, ctx, comment.id)

    assert publisher.announced == [{task.id}, {task.id}, {task.id}]
