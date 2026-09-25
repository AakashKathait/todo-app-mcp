"""Moving Tasks between Projects, re-keying Projects, and the Identifier aliases both leave behind."""

from __future__ import annotations

import uuid

import pytest
from pydantic import ValidationError

from app import service
from app.schemas import (
    ProjectCreate,
    ProjectUpdate,
    TaskCreate,
    TaskFilters,
    TaskUpdate,
)


@pytest.fixture
async def ctx(session, as_ana):
    """Ana, the Admin, with "Website" (WEB) and "Operations" (OPS)."""
    await service.create_project(session, as_ana, ProjectCreate(name="Operations", key="OPS"))
    return as_ana


async def _resolves(session, ctx, *refs: str) -> set[uuid.UUID]:
    """The Tasks these identifiers name: one id if they all name the same Task."""
    return {(await service.get_task(session, ctx, ref)).id for ref in refs}


# ---------------------------------------------------------------------------
# Moving
# ---------------------------------------------------------------------------
async def test_a_moved_task_gets_the_next_number_in_its_new_project_and_keeps_its_old_identifier(session, ctx, as_bo):
    await service.create_task(session, ctx, TaskCreate(project="OPS", title="Already in OPS"))
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Misfiled"))

    moved = await service.update_task(session, as_bo, "WEB-1", TaskUpdate(project="ops"))

    assert moved.identifier == "OPS-2"
    assert await _resolves(session, ctx, "WEB-1", "OPS-2", str(task.id)) == {task.id}


async def test_a_chain_of_moves_leaves_every_old_identifier_resolving(session, ctx):
    await service.create_project(session, ctx, ProjectCreate(name="Mobile", key="MOB"))
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Wanderer"))

    await service.update_task(session, ctx, task.id, TaskUpdate(project="OPS"))
    await service.update_task(session, ctx, "OPS-1", TaskUpdate(project="MOB"))
    back = await service.update_task(session, ctx, "web-1", TaskUpdate(project="WEB"))

    assert back.identifier == "WEB-2"  # a new number: WEB-1 is used for good
    assert await _resolves(session, ctx, "WEB-1", "OPS-1", "MOB-1", "WEB-2") == {task.id}


async def test_the_old_number_is_not_reused_in_the_project_it_left(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Leaving"))
    await service.update_task(session, ctx, "WEB-1", TaskUpdate(project="OPS"))

    newcomer = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Newcomer"))

    assert newcomer.identifier == "WEB-2"


async def test_moving_to_the_same_project_changes_nothing(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Staying"))

    same = await service.update_task(session, ctx, task.id, TaskUpdate(project="WEB"))

    assert same.identifier == "WEB-1"
    assert len(await service.task_activity(session, ctx, task.id)) == 1


async def test_moves_are_recorded_in_activity_and_never_merge(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Wanderer"))

    await service.update_task(session, ctx, task.id, TaskUpdate(project="OPS"))
    await service.update_task(session, ctx, task.id, TaskUpdate(project="WEB"))

    changes = [(e.field, e.before, e.after) for e in reversed(await service.task_activity(session, ctx, task.id))][1:]
    assert changes == [("project", "WEB-1", "OPS-1"), ("project", "OPS-1", "WEB-2")]


async def test_moving_into_or_out_of_an_archived_project_is_refused(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Here"))
    await service.create_task(session, ctx, TaskCreate(project="OPS", title="There"))
    await service.archive_project(session, ctx, "OPS")

    with pytest.raises(service.ProjectArchived, match="Operations is archived"):
        await service.update_task(session, ctx, "WEB-1", TaskUpdate(project="OPS"))
    with pytest.raises(service.ProjectArchived):
        await service.update_task(session, ctx, "OPS-1", TaskUpdate(project="WEB"))


async def test_moving_to_an_unknown_project_is_refused(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Here"))

    with pytest.raises(service.ProjectNotFound):
        await service.update_task(session, ctx, "WEB-1", TaskUpdate(project="NOPE"))


async def test_searching_an_alias_puts_that_task_first(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Moved away"))  # WEB-1, then OPS-1
    await service.update_task(session, ctx, "WEB-1", TaskUpdate(project="OPS"))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="WEB-1"))  # WEB-2, titled like the alias

    found = await service.list_tasks(session, ctx, TaskFilters(search="WEB-1"))

    assert [t.title for t in found] == ["Moved away", "WEB-1"]


# ---------------------------------------------------------------------------
# Renaming and re-keying Projects
# ---------------------------------------------------------------------------
async def test_only_admins_can_rename_or_re_key_a_project(session, ctx, as_bo):
    with pytest.raises(service.NotPermitted):
        await service.update_project(session, as_bo, "WEB", ProjectUpdate(name="Site"))
    with pytest.raises(service.NotPermitted):
        await service.update_project(session, as_bo, "WEB", ProjectUpdate(key="SITE"))

    renamed = await service.update_project(session, ctx, "WEB", ProjectUpdate(name="Site", description="The **site**"))

    assert (renamed.name, renamed.key, renamed.description) == ("Site", "WEB", "The **site**")


async def test_after_a_re_key_every_old_identifier_still_resolves(session, ctx):
    first = await service.create_task(session, ctx, TaskCreate(project="WEB", title="One"))
    second = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Two"))

    await service.update_project(session, ctx, "WEB", ProjectUpdate(key="site"))

    assert (await service.get_task(session, ctx, first.id)).identifier == "SITE-1"
    assert await _resolves(session, ctx, "WEB-1", "SITE-1") == {first.id}
    assert await _resolves(session, ctx, "WEB-2", "SITE-2") == {second.id}
    assert [p.key for p in await service.list_projects(session, ctx)] == ["OPS", "SITE"]


async def test_a_re_key_is_recorded_in_each_tasks_activity(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="One"))

    await service.update_project(session, ctx, "WEB", ProjectUpdate(key="SITE"))

    latest = (await service.task_activity(session, ctx, task.id))[0]
    assert (latest.field, latest.before, latest.after) == ("identifier", "WEB-1", "SITE-1")


async def test_re_keying_back_restores_the_old_identifiers_and_keeps_the_new_ones(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="One"))

    await service.update_project(session, ctx, "WEB", ProjectUpdate(key="SITE"))
    await service.update_project(session, ctx, "SITE", ProjectUpdate(key="WEB"))

    assert (await service.get_task(session, ctx, task.id)).identifier == "WEB-1"
    assert await _resolves(session, ctx, "WEB-1", "SITE-1") == {task.id}


async def test_a_key_another_project_has_is_refused(session, ctx):
    with pytest.raises(service.ProjectKeyTaken, match="OPS is already the key of Operations"):
        await service.update_project(session, ctx, "WEB", ProjectUpdate(key="OPS"))


async def test_a_new_project_with_a_retired_key_numbers_after_its_old_identifiers(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="One"))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Two"))
    await service.update_project(session, ctx, "WEB", ProjectUpdate(key="SITE"))

    await service.create_project(session, ctx, ProjectCreate(name="Web app", key="WEB"))
    fresh = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Fresh"))

    assert fresh.identifier == "WEB-3"
    assert (await service.get_task(session, ctx, "WEB-1")).title == "One"


async def test_a_re_key_that_would_make_an_identifier_name_two_tasks_is_refused(session, ctx):
    wanderer = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Wanderer"))  # WEB-1
    await service.update_task(session, ctx, "WEB-1", TaskUpdate(project="OPS"))  # alias WEB-1 → the wanderer
    await service.update_project(session, ctx, "WEB", ProjectUpdate(key="OLD"))  # WEB is free again
    await service.create_project(session, ctx, ProjectCreate(name="Mobile", key="MOB"))
    await service.create_task(session, ctx, TaskCreate(project="MOB", title="Mobile one"))  # MOB-1

    with pytest.raises(service.KeyStillInUse, match="WEB-1"):
        await service.update_project(session, ctx, "MOB", ProjectUpdate(key="WEB"))

    assert (await service.get_task(session, ctx, "WEB-1")).id == wanderer.id


def test_a_project_name_or_key_cannot_be_cleared():
    with pytest.raises(ValidationError):
        ProjectUpdate(name=None)
    with pytest.raises(ValidationError):
        ProjectUpdate(key=None)


async def test_a_re_key_announces_the_project_and_its_tasks(session, ctx, publisher):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="One"))
    publisher.clear()

    project = await service.update_project(session, ctx, "WEB", ProjectUpdate(key="SITE"))

    assert (publisher.announced, publisher.announced_projects) == ([{task.id}], [{project.id}])
