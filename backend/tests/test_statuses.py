"""The Task lifecycle: six Statuses, five Priorities, and the computed order."""

from __future__ import annotations

import datetime as dt

import pytest

from app import service
from app.models import TaskPriority, TaskStatus
from app.schemas import TaskCreate, TaskFilters, TaskUpdate

S = TaskStatus
P = TaskPriority


@pytest.fixture
def ctx(as_ana):
    return as_ana


async def _times(session, ctx, task_id) -> tuple[dt.datetime | None, dt.datetime | None]:
    task = await service.get_task(session, ctx, task_id)
    return task.completed_at, task.cancelled_at


async def test_new_tasks_are_todo_with_no_priority(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Untriaged"))

    assert (task.status, task.priority) == (S.todo, P.none)


@pytest.mark.parametrize("status", list(TaskStatus))
async def test_any_status_can_change_to_any_other(session, ctx, status):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Anything goes", status=S.in_review))

    changed = await service.update_task(session, ctx, task.id, TaskUpdate(status=status))

    assert changed.status is status


async def test_entering_cancelled_records_when_and_is_not_completed(session, ctx, clock):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Dropped"))

    await service.update_task(session, ctx, task.id, TaskUpdate(status=S.cancelled))

    assert await _times(session, ctx, task.id) == (None, clock.now())


async def test_a_task_created_cancelled_records_when(session, ctx, clock):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Never doing it", status=S.cancelled))

    assert await _times(session, ctx, task.id) == (None, clock.now())


async def test_leaving_cancelled_clears_the_cancelled_time(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Back on", status=S.cancelled))

    await service.update_task(session, ctx, task.id, TaskUpdate(status=S.backlog))

    assert await _times(session, ctx, task.id) == (None, None)


async def test_done_to_cancelled_swaps_completed_for_cancelled(session, ctx, clock):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Undone", status=S.done))
    clock.current += dt.timedelta(hours=1)

    await service.update_task(session, ctx, task.id, TaskUpdate(status=S.cancelled))

    assert await _times(session, ctx, task.id) == (None, clock.now())


async def test_cancelled_to_done_swaps_cancelled_for_completed(session, ctx, clock):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Did it anyway", status=S.cancelled))
    clock.current += dt.timedelta(hours=1)

    await service.update_task(session, ctx, task.id, TaskUpdate(status=S.done))

    assert await _times(session, ctx, task.id) == (clock.now(), None)


async def test_staying_done_keeps_the_original_completion_time(session, ctx, clock):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Shipped", status=S.done))
    completed = clock.now()
    clock.current += dt.timedelta(hours=1)

    await service.update_task(session, ctx, task.id, TaskUpdate(title="Shipped v1"))

    assert await _times(session, ctx, task.id) == (completed, None)


async def test_lists_follow_the_computed_order(session, ctx, clock):
    # Created oldest first; each line states why it sits where it does.
    for title, status, priority, due in [
        ("cancelled", S.cancelled, P.urgent, None),
        ("done", S.done, P.urgent, None),
        ("backlog", S.backlog, P.urgent, None),
        ("todo none", S.todo, P.none, None),
        ("todo low", S.todo, P.low, None),
        ("todo medium, no date", S.todo, P.medium, None),
        ("todo medium, due later", S.todo, P.medium, dt.date(2026, 3, 20)),
        ("todo medium, due soon", S.todo, P.medium, dt.date(2026, 3, 6)),
        ("todo medium, due soon, newer", S.todo, P.medium, dt.date(2026, 3, 6)),
        ("todo high", S.todo, P.high, None),
        ("todo urgent", S.todo, P.urgent, None),
        ("in progress", S.in_progress, P.none, None),
        ("in review", S.in_review, P.none, None),
    ]:
        clock.current += dt.timedelta(minutes=1)
        await service.create_task(session, ctx, TaskCreate(project="WEB", title=title, status=status, priority=priority, due_date=due))

    found = await service.list_tasks(session, ctx, TaskFilters())

    assert [t.title for t in found] == [
        "in review",
        "in progress",
        "todo urgent",
        "todo high",
        "todo medium, due soon, newer",
        "todo medium, due soon",
        "todo medium, due later",
        "todo medium, no date",
        "todo low",
        "todo none",
        "backlog",
        "done",
        "cancelled",
    ]


async def test_search_rank_comes_before_the_computed_order(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Mentions launch", status=S.in_review, priority=P.urgent))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Launch", status=S.backlog))

    found = await service.list_tasks(session, ctx, TaskFilters(search="launch"))

    assert [t.title for t in found] == ["Launch", "Mentions launch"]


async def test_lists_can_be_narrowed_to_open_or_to_closed_tasks(session, ctx):
    for status in TaskStatus:
        await service.create_task(session, ctx, TaskCreate(project="WEB", title=status.value, status=status))

    open_ = await service.list_tasks(session, ctx, TaskFilters(closed=False))
    closed = await service.list_tasks(session, ctx, TaskFilters(closed=True))

    assert sorted(t.title for t in open_) == ["backlog", "in_progress", "in_review", "todo"]
    assert sorted(t.title for t in closed) == ["cancelled", "done"]


async def test_stats_never_count_cancelled_as_done_or_overdue(session, ctx):
    late = dt.date(2026, 3, 1)
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Shipped", status=S.done, due_date=late))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Dropped", status=S.cancelled, due_date=late))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Late", status=S.in_review, due_date=late))

    stats = await service.stats(session, ctx)

    assert stats.by_status == {
        "backlog": 0, "todo": 0, "in_progress": 0, "in_review": 1, "done": 1, "cancelled": 1,
    }
    assert (stats.total, stats.open, stats.overdue) == (3, 1, 1)


async def test_status_and_priority_changes_appear_in_activity(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Triage me"))

    await service.update_task(session, ctx, task.id, TaskUpdate(status=S.backlog, priority=P.urgent))

    changes = [(e.field, e.before, e.after) for e in reversed(await service.task_activity(session, ctx, task.id))][1:]
    assert sorted(changes) == [("priority", "none", "urgent"), ("status", "todo", "backlog")]
