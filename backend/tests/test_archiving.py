"""Archiving (the default way to get rid of things) and hard delete (Admins only)."""

from __future__ import annotations

import dataclasses
import datetime as dt

import pytest

from app import service
from app.context import Source
from app.models import TaskStatus
from app.schemas import (
    CommentCreate,
    ProjectCreate,
    ProjectUpdate,
    TaskCreate,
    TaskFilters,
    TaskUpdate,
)


@pytest.fixture
def ctx(as_ana):
    """Ana, the Admin, with the Project "Website" (WEB)."""
    return as_ana


async def _identifiers(session, ctx, **filters) -> list[str]:
    return sorted(t.identifier for t in await service.list_tasks(session, ctx, TaskFilters(**filters)))


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------
async def test_any_member_can_archive_and_unarchive_a_task(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Old idea"))

    archived = await service.archive_task(session, as_bo, "WEB-1")
    assert archived.archived

    restored = await service.unarchive_task(session, as_bo, task.id)
    assert not restored.archived


async def test_archived_tasks_leave_default_lists_and_an_archived_filter_shows_them(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Keep"))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Shelve"))
    await service.archive_task(session, ctx, "WEB-2")

    assert await _identifiers(session, ctx) == ["WEB-1"]
    assert await _identifiers(session, ctx, archived=True) == ["WEB-2"]
    assert await _identifiers(session, ctx, archived=None) == ["WEB-1", "WEB-2"]
    assert await service.count_tasks(session, ctx, TaskFilters()) == 1


async def test_archived_tasks_are_left_out_of_search_and_stats(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Launch plan", due_date=dt.date(2026, 3, 1)))
    await service.archive_task(session, ctx, "WEB-1")

    assert await _identifiers(session, ctx, search="launch") == []
    stats = await service.stats(session, ctx)
    assert (stats.total, stats.open, stats.overdue) == (0, 0, 0)


async def test_an_archived_task_can_still_be_fetched_by_its_identifier(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Shelved"))
    await service.archive_task(session, ctx, "WEB-1")

    assert (await service.get_task(session, ctx, "WEB-1")).title == "Shelved"


async def test_archiving_and_unarchiving_appear_in_activity_and_never_merge(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Back and forth"))

    await service.archive_task(session, ctx, task.id)
    await service.unarchive_task(session, ctx, task.id)
    await service.archive_task(session, ctx, task.id)

    changes = [(e.field, e.before, e.after) for e in reversed(await service.task_activity(session, ctx, task.id))][1:]
    assert changes == [("archived", False, True), ("archived", True, False), ("archived", False, True)]


async def test_archiving_an_archived_task_changes_nothing(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Once"))
    await service.archive_task(session, ctx, task.id)

    await service.archive_task(session, ctx, task.id)

    assert len(await service.task_activity(session, ctx, task.id)) == 2


async def test_archiving_announces_the_task(session, ctx, publisher):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Shelve"))
    publisher.clear()

    await service.archive_task(session, ctx, task.id)

    assert publisher.announced == [{task.id}]


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------
async def test_only_admins_can_archive_or_unarchive_a_project(session, ctx, as_bo):
    with pytest.raises(service.NotPermitted):
        await service.archive_project(session, as_bo, "WEB")

    archived = await service.archive_project(session, ctx, "WEB")
    assert archived.archived_at is not None

    with pytest.raises(service.NotPermitted):
        await service.unarchive_project(session, as_bo, "WEB")
    assert (await service.unarchive_project(session, ctx, "WEB")).archived_at is None


async def test_an_archived_project_and_its_tasks_leave_default_views(session, ctx):
    await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Website work"))
    await service.create_task(session, ctx, TaskCreate(project="OPS", title="Ops work"))

    await service.archive_project(session, ctx, "OPS")

    assert [p.key for p in await service.list_projects(session, ctx)] == ["WEB"]
    assert [p.key for p in await service.list_projects(session, ctx, archived=True)] == ["OPS"]
    assert await _identifiers(session, ctx) == ["WEB-1"]
    assert await _identifiers(session, ctx, archived=True) == ["OPS-1"]
    assert (await service.stats(session, ctx)).total == 1
    assert (await service.get_task(session, ctx, "OPS-1")).archived


async def test_tasks_in_an_archived_project_are_read_only(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Frozen"))
    await service.archive_project(session, ctx, "WEB")

    refusals = [
        service.update_task(session, ctx, task.id, TaskUpdate(title="Thawed")),
        service.update_task(session, ctx, task.id, TaskUpdate(status=TaskStatus.done)),
        service.archive_task(session, ctx, task.id),
        service.add_comment(session, ctx, task.id, CommentCreate(body="Anyone?")),
        service.create_task(session, ctx, TaskCreate(project="WEB", title="New work")),
    ]
    for refused in refusals:
        with pytest.raises(service.ProjectArchived, match="Website is archived"):
            await refused

    assert (await service.get_task(session, ctx, task.id)).title == "Frozen"


async def test_unarchiving_a_project_makes_its_tasks_editable_again(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Frozen"))
    await service.archive_project(session, ctx, "WEB")
    await service.unarchive_project(session, ctx, "WEB")

    thawed = await service.update_task(session, ctx, task.id, TaskUpdate(title="Thawed"))

    assert thawed.title == "Thawed"


# ---------------------------------------------------------------------------
# Hard delete
# ---------------------------------------------------------------------------
async def test_only_admins_can_delete_a_task_permanently(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Mistake"))

    with pytest.raises(service.NotPermitted, match="Archive it instead"):
        await service.delete_task(session, as_bo, task.id)

    await service.delete_task(session, ctx, task.id)
    with pytest.raises(service.TaskNotFound):
        await service.get_task(session, ctx, "WEB-1")


async def test_deleting_a_task_removes_everything_attached_and_its_number_stays_used(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Mistake", assignees=[ctx.actor.id]))
    await service.add_comment(session, ctx, task.id, CommentCreate(body="Oops"))

    await service.delete_task(session, ctx, task.id)
    next_task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Next"))

    assert next_task.identifier == "WEB-2"
    assert await service.list_tasks(session, ctx, TaskFilters(archived=None)) == [next_task]


async def test_only_admins_can_delete_a_project_permanently_with_everything_in_it(session, ctx, as_bo):
    await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))
    task = await service.create_task(session, ctx, TaskCreate(project="OPS", title="Ops work"))
    await service.add_comment(session, ctx, task.id, CommentCreate(body="Note"))

    with pytest.raises(service.NotPermitted):
        await service.delete_project(session, as_bo, "OPS")

    await service.delete_project(session, ctx, "OPS")

    assert [p.key for p in await service.list_projects(session, ctx, archived=None)] == ["WEB"]
    with pytest.raises(service.TaskNotFound):
        await service.get_task(session, ctx, task.id)


async def test_deleting_a_project_announces_it(session, ctx, publisher):
    project = await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))
    publisher.clear()

    await service.delete_project(session, ctx, "OPS")

    assert publisher.announced_projects == [{project.id}]


async def test_a_deleted_projects_key_carries_on_numbering_when_taken_again(session, ctx):
    await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))
    for title in ("One", "Two"):
        await service.create_task(session, ctx, TaskCreate(project="OPS", title=title))
    await service.delete_project(session, ctx, "OPS")

    await service.create_project(session, ctx, ProjectCreate(name="Operations again", key="OPS"))
    fresh = await service.create_task(session, ctx, TaskCreate(project="OPS", title="Fresh"))

    assert fresh.identifier == "OPS-3"


async def test_deleting_a_moved_task_never_frees_its_identifier_aliases(session, ctx):
    await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))
    for title in ("One", "Two", "Three"):
        await service.create_task(session, ctx, TaskCreate(project="WEB", title=title))
    await service.update_task(session, ctx, "WEB-3", TaskUpdate(project="OPS"))  # WEB-3 is now an alias
    await service.delete_task(session, ctx, "OPS-1")

    with pytest.raises(service.TaskNotFound):
        await service.get_task(session, ctx, "WEB-3")
    await service.update_project(session, ctx, "WEB", ProjectUpdate(key="SITE"))
    await service.create_project(session, ctx, ProjectCreate(name="Web app", key="WEB"))
    fresh = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Fresh"))

    assert fresh.identifier == "WEB-4"


async def test_deleting_a_task_takes_its_notifications_with_it(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Mistake", assignees=[as_bo.actor.id]))
    assert len(await service.list_notifications(session, as_bo)) == 1

    await service.delete_task(session, ctx, task.id)

    assert await service.list_notifications(session, as_bo) == []


async def test_hard_delete_re_keying_and_project_archiving_are_web_only(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Keep"))
    through_claude = dataclasses.replace(ctx, source=Source.claude)  # Ana is an Admin

    refusals = [
        service.delete_task(session, through_claude, "WEB-1"),
        service.delete_project(session, through_claude, "WEB"),
        service.update_project(session, through_claude, "WEB", ProjectUpdate(key="SITE")),
        service.archive_project(session, through_claude, "WEB"),
        service.unarchive_project(session, through_claude, "WEB"),
    ]
    for refused in refusals:
        with pytest.raises(service.NotPermitted, match="web app"):
            await refused

    assert (await service.get_task(session, ctx, "WEB-1")).identifier == "WEB-1"


async def test_archiving_a_project_is_recorded_in_each_of_its_tasks_activity(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Frozen"))

    await service.archive_project(session, ctx, "WEB")
    await service.unarchive_project(session, ctx, "WEB")

    changes = [(e.field, e.before, e.after) for e in reversed(await service.task_activity(session, ctx, "WEB-1"))][1:]
    assert changes == [("project_archived", False, True), ("project_archived", True, False)]
