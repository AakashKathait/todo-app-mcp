"""Activity: what happened to a Task, who did it, and whether through the web or Claude."""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid

import pytest

from app import service
from app.context import Source
from app.models import ActivityKind, TaskStatus
from app.schemas import Identity, InvitationCreate, JoinRequest, TaskCreate, TaskUpdate


@pytest.fixture
def ctx(as_ana):
    return as_ana


def _entries(activity) -> list[tuple]:
    """Oldest first, as (kind, field, before, after, actor, source)."""
    return [
        (e.kind.value, e.field, e.before, e.after, e.actor.display_name, e.source.value)
        for e in reversed(activity)
    ]


async def test_creating_a_task_is_recorded_with_its_actor_and_source(session, ctx, clock):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Draft"))

    activity = await service.task_activity(session, ctx, task.id)

    assert _entries(activity) == [("created", None, None, None, "Ana", "web")]
    assert activity[0].created_at == clock.now()


async def test_each_changed_field_is_recorded_with_before_and_after(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Draft", due_date=dt.date(2026, 3, 9)))

    await service.update_task(
        session, ctx, task.id, TaskUpdate(title="Draft v2", due_date=None, tags=[])  # tags unchanged
    )

    changes = _entries(await service.task_activity(session, ctx, task.id))[1:]
    assert sorted(changes) == [
        ("changed", "due_date", "2026-03-09", None, "Ana", "web"),
        ("changed", "title", "Draft", "Draft v2", "Ana", "web"),
    ]


async def test_quick_successive_edits_to_a_field_merge_into_one_entry(session, ctx, clock):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="A"))

    for title in ("AB", "ABC", "ABCD"):
        clock.current += dt.timedelta(minutes=2)
        await service.update_task(session, ctx, task.id, TaskUpdate(title=title))

    changes = _entries(await service.task_activity(session, ctx, task.id))[1:]
    assert changes == [("changed", "title", "A", "ABCD", "Ana", "web")]


async def test_an_edit_just_inside_five_minutes_merges(session, ctx, clock):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="A"))
    await service.update_task(session, ctx, task.id, TaskUpdate(title="B"))

    clock.current += dt.timedelta(minutes=5)
    await service.update_task(session, ctx, task.id, TaskUpdate(title="C"))

    assert len(await service.task_activity(session, ctx, task.id)) == 2


async def test_an_edit_just_outside_five_minutes_starts_a_new_entry(session, ctx, clock):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="A"))
    await service.update_task(session, ctx, task.id, TaskUpdate(title="B"))

    clock.current += dt.timedelta(minutes=5, seconds=1)
    await service.update_task(session, ctx, task.id, TaskUpdate(title="C"))

    changes = _entries(await service.task_activity(session, ctx, task.id))[1:]
    assert [(before, after) for _, _, before, after, _, _ in changes] == [("A", "B"), ("B", "C")]


async def test_only_consecutive_edits_merge_so_the_feed_stays_in_time_order(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="A"))

    await service.update_task(session, ctx, task.id, TaskUpdate(title="B"))
    await service.update_task(session, ctx, task.id, TaskUpdate(status=TaskStatus.done))
    await service.update_task(session, ctx, task.id, TaskUpdate(title="C"))

    changes = _entries(await service.task_activity(session, ctx, task.id))[1:]
    assert [(field, before, after) for _, field, before, after, _, _ in changes] == [
        ("title", "A", "B"),
        ("status", "todo", "done"),
        ("title", "B", "C"),
    ]


async def test_editing_two_fields_together_twice_keeps_the_feed_in_order(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="A", description="x"))

    await service.update_task(session, ctx, task.id, TaskUpdate(title="B", description="y", description_version=0))
    await service.update_task(session, ctx, task.id, TaskUpdate(title="C", description="z", description_version=1))

    changes = _entries(await service.task_activity(session, ctx, task.id))[1:]
    # Neither pair is consecutive with its earlier self, so nothing merges and order holds.
    assert [(field, after) for _, field, _, after, _, _ in changes] == [
        ("title", "B"),
        ("description", "y"),
        ("title", "C"),
        ("description", "z"),
    ]


async def test_edits_through_a_different_source_are_not_merged(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="A"))
    await service.update_task(session, ctx, task.id, TaskUpdate(title="B"))

    through_claude = dataclasses.replace(ctx, source=Source.claude)
    await service.update_task(session, through_claude, task.id, TaskUpdate(title="C"))

    changes = _entries(await service.task_activity(session, ctx, task.id))[1:]
    assert [(after, source) for _, _, _, after, _, source in changes] == [("B", "web"), ("C", "claude")]


async def test_edits_by_a_different_actor_are_not_merged(session, ctx):
    await service.invite(session, ctx, InvitationCreate(email="bo@example.com"))
    bo = await service.join(
        session, ctx, Identity(auth_user_id=uuid.uuid4(), email="bo@example.com"), JoinRequest(display_name="Bo")
    )
    as_bo = dataclasses.replace(ctx, actor=bo)
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="A"))
    await service.update_task(session, ctx, task.id, TaskUpdate(title="B"))

    await service.update_task(session, as_bo, task.id, TaskUpdate(title="C"))
    await service.update_task(session, ctx, task.id, TaskUpdate(title="D"))

    changes = _entries(await service.task_activity(session, ctx, task.id))[1:]
    assert [(after, actor) for _, _, _, after, actor, _ in changes] == [("B", "Ana"), ("C", "Bo"), ("D", "Ana")]


async def test_status_changes_are_never_merged(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="A"))

    await service.update_task(session, ctx, task.id, TaskUpdate(status=TaskStatus.in_progress))
    await service.update_task(session, ctx, task.id, TaskUpdate(status=TaskStatus.done))

    changes = _entries(await service.task_activity(session, ctx, task.id))[1:]
    assert [(before, after) for _, _, before, after, _, _ in changes] == [("todo", "in_progress"), ("in_progress", "done")]


async def test_changing_a_task_needs_an_actor(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="A"))
    nobody = dataclasses.replace(ctx, actor=None)

    with pytest.raises(service.NotAMember):
        await service.create_task(session, nobody, TaskCreate(project="WEB", title="B"))
    with pytest.raises(service.NotAMember):
        await service.update_task(session, nobody, task.id, TaskUpdate(title="C"))


async def test_the_newest_entry_comes_first(session, ctx, clock):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="A"))
    clock.current += dt.timedelta(minutes=10)
    await service.update_task(session, ctx, task.id, TaskUpdate(title="B"))

    activity = await service.task_activity(session, ctx, task.id)

    assert [e.kind for e in activity] == [ActivityKind.changed, ActivityKind.created]
