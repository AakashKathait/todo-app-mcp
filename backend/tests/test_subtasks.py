"""Subtasks: one level of Tasks inside a Task, in the same Project."""

from __future__ import annotations

import datetime as dt

import pytest
from pydantic import ValidationError

from app import service
from app.models import TaskStatus
from app.schemas import ProjectCreate, TaskCreate, TaskUpdate

S = TaskStatus


@pytest.fixture
async def ctx(session, as_ana):
    """Ana, with "Website" (WEB) and "Operations" (OPS), and a parent Task WEB-1."""
    await service.create_project(session, as_ana, ProjectCreate(name="Operations", key="OPS"))
    await service.create_task(session, as_ana, TaskCreate(project="WEB", title="Launch"))
    return as_ana


async def _sub(session, ctx, title, parent="WEB-1", **fields):
    return await service.create_task(session, ctx, TaskCreate(parent=parent, title=title, **fields))


def _subtasks(task) -> list[tuple[str, str]]:
    return [(sub.identifier, sub.status.value) for sub in task.subtasks]


async def _activity(session, ctx, ref) -> list[tuple]:
    return [(e.field, e.before, e.after) for e in reversed(await service.task_activity(session, ctx, ref))][1:]


# ---------------------------------------------------------------------------
# Making Subtasks
# ---------------------------------------------------------------------------
async def test_a_subtask_lives_in_its_parents_project(session, ctx):
    sub = await _sub(session, ctx, "Write the copy", assignees=[ctx.actor.id])

    assert (sub.identifier, sub.parent.identifier) == ("WEB-2", "WEB-1")
    assert _subtasks(await service.get_task(session, ctx, "WEB-1")) == [("WEB-2", "todo")]


def test_a_task_needs_a_project_or_a_parent():
    with pytest.raises(ValidationError, match="project"):
        TaskCreate(title="Floating")


async def test_a_subtask_in_another_project_is_refused(session, ctx):
    with pytest.raises(service.RuleViolated, match="same project as its parent"):
        await service.create_task(session, ctx, TaskCreate(project="OPS", parent="WEB-1", title="Elsewhere"))


async def test_subtasks_cant_have_subtasks(session, ctx):
    await _sub(session, ctx, "Write the copy")

    with pytest.raises(service.RuleViolated, match="WEB-2 is itself a subtask"):
        await _sub(session, ctx, "Too deep", parent="WEB-2")


async def test_an_existing_task_can_become_a_subtask_and_back(session, ctx):
    loose = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Loose end"))

    adopted = await service.update_task(session, ctx, loose.id, TaskUpdate(parent="WEB-1"))
    assert adopted.parent.identifier == "WEB-1"

    freed = await service.update_task(session, ctx, loose.id, TaskUpdate(parent=None))
    assert freed.parent is None
    assert await _activity(session, ctx, loose.id) == [("parent", None, "WEB-1"), ("parent", "WEB-1", None)]


async def test_a_task_with_subtasks_cant_become_a_subtask(session, ctx):
    await _sub(session, ctx, "Write the copy")
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Other parent"))  # WEB-3

    with pytest.raises(service.RuleViolated, match="WEB-1 has subtasks"):
        await service.update_task(session, ctx, "WEB-1", TaskUpdate(parent="WEB-3"))


async def test_a_task_cant_be_its_own_parent_or_have_a_parent_elsewhere(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="OPS", title="Ops work"))

    with pytest.raises(service.RuleViolated, match="own parent"):
        await service.update_task(session, ctx, "WEB-1", TaskUpdate(parent="WEB-1"))
    with pytest.raises(service.RuleViolated, match="same project as its parent"):
        await service.update_task(session, ctx, "OPS-1", TaskUpdate(parent="WEB-1"))


# ---------------------------------------------------------------------------
# Completing and cancelling
# ---------------------------------------------------------------------------
async def test_a_parent_cant_be_done_while_a_subtask_is_open_and_the_error_lists_them(session, ctx):
    await _sub(session, ctx, "One")
    await _sub(session, ctx, "Two", status=S.done)
    await _sub(session, ctx, "Three", status=S.in_progress)

    with pytest.raises(service.OpenSubtasks, match="WEB-2, WEB-4") as refused:
        await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=S.done))

    assert refused.value.identifiers == ["WEB-2", "WEB-4"]
    assert (await service.get_task(session, ctx, "WEB-1")).status is S.todo


async def test_cancelled_subtasks_count_as_closed(session, ctx):
    await _sub(session, ctx, "Done", status=S.done)
    await _sub(session, ctx, "Dropped", status=S.cancelled)

    parent = await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=S.done))

    assert parent.status is S.done


async def test_cancelling_a_parent_cancels_its_open_subtasks_each_in_its_own_activity(session, ctx):
    await _sub(session, ctx, "Open one")
    await _sub(session, ctx, "Finished", status=S.done)

    parent = await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=S.cancelled))

    assert _subtasks(parent) == [("WEB-2", "cancelled"), ("WEB-3", "done")]
    assert await _activity(session, ctx, "WEB-2") == [("status", "todo", "cancelled")]
    assert await _activity(session, ctx, "WEB-3") == []
    assert await _activity(session, ctx, "WEB-1") == [("status", "todo", "cancelled")]


async def test_a_done_parent_gets_no_new_open_subtasks(session, ctx):
    await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=S.done))
    loose = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Loose end"))

    with pytest.raises(service.RuleViolated, match="reopen WEB-1 first"):
        await _sub(session, ctx, "Late addition")
    with pytest.raises(service.RuleViolated, match="reopen WEB-1 first"):
        await service.update_task(session, ctx, loose.id, TaskUpdate(parent="WEB-1"))


async def test_a_subtask_of_a_done_parent_cant_be_reopened(session, ctx):
    await _sub(session, ctx, "Finished", status=S.done)
    await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=S.done))

    with pytest.raises(service.RuleViolated, match="reopen WEB-1 first"):
        await service.update_task(session, ctx, "WEB-2", TaskUpdate(status=S.todo))

    # Closed to Closed is fine: it stays finished either way.
    assert (await service.update_task(session, ctx, "WEB-2", TaskUpdate(status=S.cancelled))).status is S.cancelled


# ---------------------------------------------------------------------------
# Moving and archiving
# ---------------------------------------------------------------------------
async def test_moving_a_parent_moves_its_subtasks_with_aliases_and_activity(session, ctx):
    one = await _sub(session, ctx, "One")
    two = await _sub(session, ctx, "Two")

    moved = await service.update_task(session, ctx, "WEB-1", TaskUpdate(project="OPS"))

    assert (moved.identifier, _subtasks(moved)) == ("OPS-1", [("OPS-2", "todo"), ("OPS-3", "todo")])
    assert (await service.get_task(session, ctx, "WEB-2")).id == one.id
    assert (await service.get_task(session, ctx, "WEB-3")).id == two.id
    assert await _activity(session, ctx, "OPS-2") == [("project", "WEB-2", "OPS-2")]


async def test_a_subtask_cant_move_on_its_own(session, ctx):
    await _sub(session, ctx, "One")

    with pytest.raises(service.RuleViolated, match="move WEB-1 instead"):
        await service.update_task(session, ctx, "WEB-2", TaskUpdate(project="OPS"))


async def test_archiving_a_parent_archives_its_subtasks_and_unarchiving_brings_them_back(session, ctx):
    await _sub(session, ctx, "One")

    await service.archive_task(session, ctx, "WEB-1")
    assert (await service.get_task(session, ctx, "WEB-2")).archived
    assert await _activity(session, ctx, "WEB-2") == [("archived", False, True)]

    await service.unarchive_task(session, ctx, "WEB-1")
    assert not (await service.get_task(session, ctx, "WEB-2")).archived


async def test_deleting_a_parent_deletes_its_subtasks(session, ctx):
    await _sub(session, ctx, "One")

    await service.delete_task(session, ctx, "WEB-1")

    with pytest.raises(service.TaskNotFound):
        await service.get_task(session, ctx, "WEB-2")


async def test_an_archived_open_subtask_still_keeps_its_parent_from_being_done(session, ctx):
    await _sub(session, ctx, "Shelved but open")
    await service.archive_task(session, ctx, "WEB-2")

    with pytest.raises(service.OpenSubtasks, match="WEB-2"):
        await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=S.done))


async def test_cancelling_a_parent_cancels_its_archived_open_subtasks_too(session, ctx):
    await _sub(session, ctx, "Shelved but open")
    await service.archive_task(session, ctx, "WEB-2")

    await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=S.cancelled))

    assert (await service.get_task(session, ctx, "WEB-2")).status is S.cancelled


async def test_unarchiving_a_parent_brings_back_only_the_subtasks_archived_with_it(session, ctx, clock):
    await _sub(session, ctx, "Archived on its own")
    await _sub(session, ctx, "Archived with the parent")
    await service.archive_task(session, ctx, "WEB-2")
    clock.current += dt.timedelta(minutes=1)
    await service.archive_task(session, ctx, "WEB-1")

    await service.unarchive_task(session, ctx, "WEB-1")

    assert (await service.get_task(session, ctx, "WEB-2")).archived
    assert not (await service.get_task(session, ctx, "WEB-3")).archived


async def test_an_archived_parent_gets_no_subtasks_and_its_subtasks_stay_archived_with_it(session, ctx):
    await _sub(session, ctx, "One")
    loose = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Loose end"))  # WEB-3
    await service.archive_task(session, ctx, "WEB-1")

    with pytest.raises(service.RuleViolated, match="WEB-1 is archived"):
        await _sub(session, ctx, "Late addition")
    with pytest.raises(service.RuleViolated, match="WEB-1 is archived"):
        await service.update_task(session, ctx, loose.id, TaskUpdate(parent="WEB-1"))
    with pytest.raises(service.RuleViolated, match="unarchive WEB-1 first"):
        await service.unarchive_task(session, ctx, "WEB-2")
