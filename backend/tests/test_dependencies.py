"""Dependencies: one Task blocked by another, and Blocked worked out from them."""

from __future__ import annotations

import pytest

from app import service
from app.models import TaskStatus
from app.schemas import ProjectCreate, TaskCreate, TaskFilters, TaskUpdate

S = TaskStatus


@pytest.fixture
async def ctx(session, as_ana):
    """Ana, with WEB-1, WEB-2, WEB-3 and, in Operations, OPS-1."""
    await service.create_project(session, as_ana, ProjectCreate(name="Operations", key="OPS"))
    for title in ("Design", "Build", "Ship"):
        await service.create_task(session, as_ana, TaskCreate(project="WEB", title=title))
    await service.create_task(session, as_ana, TaskCreate(project="OPS", title="Provision"))
    return as_ana


async def _blocked(session, ctx, ref) -> bool:
    return (await service.get_task(session, ctx, ref)).blocked


async def test_a_task_can_be_blocked_by_one_in_another_project(session, ctx):
    blocked = await service.add_dependency(session, ctx, "WEB-3", blocked_by="OPS-1")

    assert blocked.blocked
    assert [t.identifier for t in blocked.blockers] == ["OPS-1"]
    assert [t.identifier for t in (await service.get_task(session, ctx, "OPS-1")).blocking] == ["WEB-3"]


async def test_a_task_cant_block_itself(session, ctx):
    with pytest.raises(service.RuleViolated, match="can't block itself"):
        await service.add_dependency(session, ctx, "WEB-1", blocked_by="WEB-1")


async def test_a_direct_cycle_is_refused(session, ctx):
    await service.add_dependency(session, ctx, "WEB-2", blocked_by="WEB-1")

    with pytest.raises(service.DependencyCycle, match="WEB-2 → WEB-1 → WEB-2"):
        await service.add_dependency(session, ctx, "WEB-1", blocked_by="WEB-2")


async def test_a_longer_cycle_is_refused_and_named(session, ctx):
    await service.add_dependency(session, ctx, "WEB-2", blocked_by="WEB-1")
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-2")
    await service.add_dependency(session, ctx, "OPS-1", blocked_by="WEB-3")

    with pytest.raises(service.DependencyCycle, match="OPS-1 → WEB-1 → WEB-2 → WEB-3 → OPS-1"):
        await service.add_dependency(session, ctx, "WEB-1", blocked_by="OPS-1")

    assert not await _blocked(session, ctx, "WEB-1")


async def test_blocked_follows_the_blockers_state(session, ctx):
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")
    assert await _blocked(session, ctx, "WEB-3")

    for status in (S.done, S.cancelled):
        await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=status))
        assert not await _blocked(session, ctx, "WEB-3"), status

    await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=S.in_progress))
    assert await _blocked(session, ctx, "WEB-3")

    await service.archive_task(session, ctx, "WEB-1")
    assert not await _blocked(session, ctx, "WEB-3")


async def test_a_blocker_in_an_archived_project_doesnt_block(session, ctx):
    await service.add_dependency(session, ctx, "WEB-1", blocked_by="OPS-1")

    await service.archive_project(session, ctx, "OPS")

    assert not await _blocked(session, ctx, "WEB-1")


async def test_one_open_blocker_is_enough(session, ctx):
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-2")

    await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=S.done))

    assert await _blocked(session, ctx, "WEB-3")


async def test_changing_the_status_of_a_blocked_task_succeeds_with_a_warning_naming_the_blockers(session, ctx):
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-2")
    await service.update_task(session, ctx, "WEB-2", TaskUpdate(status=S.done))
    # Read each result straight away: both are the same Task, so the second update overwrites the first.
    started = await service.update_task(session, ctx, "WEB-3", TaskUpdate(status=S.in_progress))
    on_starting = (started.status, started.warning)
    finished = await service.update_task(session, ctx, "WEB-3", TaskUpdate(status=S.done))

    warning = "WEB-3 is Blocked by WEB-1, which is still open."
    assert on_starting == (S.in_progress, warning)
    assert (finished.status, finished.warning) == (S.done, warning)


async def test_no_warning_when_nothing_blocks_or_the_status_is_left_alone(session, ctx):
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")

    retitled = await service.update_task(session, ctx, "WEB-3", TaskUpdate(title="Ship it"))
    same_status = await service.update_task(session, ctx, "WEB-3", TaskUpdate(status=S.todo))
    unblocked = await service.update_task(session, ctx, "WEB-2", TaskUpdate(status=S.in_progress))

    assert (retitled.warning, same_status.warning, unblocked.warning) == (None, None, None)


async def test_removing_a_dependency_unblocks(session, ctx):
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")

    freed = await service.remove_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")

    assert (freed.blocked, freed.blockers) == (False, [])


async def test_dependency_changes_appear_in_both_tasks_activity(session, ctx):
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")  # already there: no change
    await service.remove_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")

    def changes(activity):
        return [(e.field, e.before, e.after) for e in reversed(activity)][1:]

    assert changes(await service.task_activity(session, ctx, "WEB-3")) == [
        ("blocked_by", [], ["WEB-1"]),
        ("blocked_by", ["WEB-1"], []),
    ]
    assert changes(await service.task_activity(session, ctx, "WEB-1")) == [
        ("blocks", [], ["WEB-3"]),
        ("blocks", ["WEB-3"], []),
    ]


async def test_lists_can_be_filtered_by_blocked(session, ctx):
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")

    blocked = await service.list_tasks(session, ctx, TaskFilters(blocked=True))
    free = await service.list_tasks(session, ctx, TaskFilters(blocked=False, project="WEB"))

    assert [t.identifier for t in blocked] == ["WEB-3"]
    assert sorted(t.identifier for t in free) == ["WEB-1", "WEB-2"]


async def test_deleting_a_blocker_removes_the_dependency(session, ctx):
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")

    await service.delete_task(session, ctx, "WEB-1")

    assert (await service.get_task(session, ctx, "WEB-3")).blockers == []


async def test_dependencies_in_an_archived_project_cant_change(session, ctx):
    await service.archive_project(session, ctx, "OPS")

    with pytest.raises(service.ProjectArchived):
        await service.add_dependency(session, ctx, "OPS-1", blocked_by="WEB-1")
