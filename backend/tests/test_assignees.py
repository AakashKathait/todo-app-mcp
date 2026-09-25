"""Assignees: any number of active Members per Task, or none."""

from __future__ import annotations

import dataclasses
import uuid

import pytest

from app import service
from app.models import TaskStatus
from app.schemas import Identity, InvitationCreate, JoinRequest, TaskCreate, TaskFilters, TaskUpdate


@pytest.fixture
def ctx(as_ana):
    return as_ana


@pytest.fixture
async def bo(session, ctx):
    await service.invite(session, ctx, InvitationCreate(email="bo@example.com"))
    return await service.join(
        session, ctx, Identity(auth_user_id=uuid.uuid4(), email="bo@example.com"), JoinRequest(display_name="Bo")
    )


def _names(task) -> list[str]:
    return [member.display_name for member in task.assignees]


async def test_a_task_can_have_several_assignees_or_none(session, ctx, bo):
    ana = ctx.actor

    shared = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Pair on it", assignees=[ana.id, bo.id]))
    unowned = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Anyone"))

    assert _names(await service.get_task(session, ctx, shared.id)) == ["Ana", "Bo"]
    assert _names(await service.get_task(session, ctx, unowned.id)) == []


async def test_assignees_can_be_added_and_removed(session, ctx, bo):
    ana = ctx.actor
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Hand over", assignees=[ana.id]))

    handed_over = await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[bo.id]))
    assert _names(handed_over) == ["Bo"]

    nobody = await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[]))
    assert _names(nobody) == []


async def test_a_deactivated_member_cannot_be_assigned(session, ctx, bo):
    await service.deactivate(session, ctx, bo.id)
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Too late"))

    with pytest.raises(service.AssigneeDeactivated, match="Bo is deactivated"):
        await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[bo.id]))
    with pytest.raises(service.AssigneeDeactivated):
        await service.create_task(session, ctx, TaskCreate(project="WEB", title="Also too late", assignees=[bo.id]))


async def test_someone_who_isnt_a_member_cannot_be_assigned(session, ctx):
    with pytest.raises(service.MemberNotFound):
        await service.create_task(session, ctx, TaskCreate(project="WEB", title="Ghost", assignees=[uuid.uuid4()]))


async def test_lists_can_be_filtered_by_assignee(session, ctx, bo):
    ana = ctx.actor
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Ana's", assignees=[ana.id]))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Both", assignees=[ana.id, bo.id]))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Nobody's"))

    found = await service.list_tasks(session, ctx, TaskFilters(assignee=bo.id))

    assert [t.title for t in found] == ["Both"]
    assert await service.count_tasks(session, ctx, TaskFilters(assignee=ana.id)) == 2


async def test_assignee_changes_are_recorded_and_never_merged(session, ctx, bo):
    ana = ctx.actor
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Hand over"))

    await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[ana.id]))
    await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[ana.id, bo.id]))

    changes = [(e.field, e.before, e.after) for e in reversed(await service.task_activity(session, ctx, task.id))][1:]
    assert changes == [("assignees", [], ["Ana"]), ("assignees", ["Ana"], ["Ana", "Bo"])]


async def test_an_unchanged_assignee_list_records_nothing(session, ctx, bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Same", assignees=[bo.id]))

    await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[bo.id]))

    assert len(await service.task_activity(session, ctx, task.id)) == 1


async def test_deactivating_a_member_removes_them_from_open_tasks_only(session, ctx, bo):
    ana = ctx.actor
    open_task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Open", assignees=[ana.id, bo.id]))
    done_task = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Done", status=TaskStatus.done, assignees=[bo.id])
    )
    cancelled = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Cancelled", status=TaskStatus.cancelled, assignees=[bo.id])
    )

    await service.deactivate(session, ctx, bo.id)

    assert _names(await service.get_task(session, ctx, open_task.id)) == ["Ana"]
    assert _names(await service.get_task(session, ctx, done_task.id)) == ["Bo"]
    assert _names(await service.get_task(session, ctx, cancelled.id)) == ["Bo"]

    open_activity = await service.task_activity(session, ctx, open_task.id)
    assert [(e.field, e.before, e.after, e.actor.display_name) for e in open_activity][:1] == [
        ("assignees", ["Ana", "Bo"], ["Ana"], "Ana")
    ]
    assert len(await service.task_activity(session, ctx, done_task.id)) == 1


async def test_deactivating_announces_the_tasks_it_changed(session, ctx, bo, publisher):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Open", assignees=[bo.id]))
    publisher.clear()

    await service.deactivate(session, ctx, bo.id)

    assert publisher.announced == [{task.id}]


async def test_a_member_can_assign_themselves(session, ctx, bo):
    as_bo = dataclasses.replace(ctx, actor=bo)
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Up for grabs"))

    mine = await service.update_task(session, as_bo, task.id, TaskUpdate(assignees=[bo.id]))

    assert _names(mine) == ["Bo"]


async def test_a_deactivated_assignee_kept_on_a_closed_task_doesnt_block_changing_the_others(session, ctx, bo):
    ana = ctx.actor
    task = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Shipped", status=TaskStatus.done, assignees=[bo.id])
    )
    await service.deactivate(session, ctx, bo.id)

    both = await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[bo.id, ana.id]))
    assert _names(both) == ["Ana", "Bo"]

    just_ana = await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[ana.id]))
    assert _names(just_ana) == ["Ana"]
    with pytest.raises(service.AssigneeDeactivated):
        await service.update_task(session, ctx, task.id, TaskUpdate(assignees=[bo.id]))
