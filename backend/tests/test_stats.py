"""Stats: how the team's work is going, for the Workspace or one Project."""

from __future__ import annotations

import dataclasses
import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from app import service
from app.models import TaskStatus
from app.schemas import ProjectCreate, TaskCreate, TaskUpdate

S = TaskStatus


@pytest.fixture
async def ctx(session, as_ana):
    await service.create_project(session, as_ana, ProjectCreate(name="Operations", key="OPS"))
    return as_ana


async def _finished(session, ctx, clock, title, at: dt.datetime, status=S.done, project="WEB"):
    """A Task that reached `status` at `at` (the clock is put back afterwards)."""
    now = clock.current
    clock.current = at
    await service.create_task(session, ctx, TaskCreate(project=project, title=title, status=status))
    clock.current = now


async def test_open_and_overdue_are_counted_per_assignee_once_for_each(session, ctx, as_bo):
    ana, bo = ctx.actor.id, as_bo.actor.id
    late = dt.date(2026, 3, 1)
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Shared, late", due_date=late, assignees=[ana, bo]))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Ana's", assignees=[ana]))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Nobody's", due_date=late))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Bo's, done", status=S.done, assignees=[bo]))

    stats = await service.stats(session, ctx)

    assert [(a.member.display_name, a.open, a.overdue) for a in stats.by_assignee] == [("Ana", 2, 1), ("Bo", 1, 1)]
    assert (stats.open, stats.overdue) == (3, 2)


async def test_completed_in_the_last_seven_days_counts_done_never_cancelled(session, ctx, clock):
    # The fixed clock reads Wednesday 2026-03-04 10:00 UTC: the last seven days start 2026-02-26.
    await _finished(session, ctx, clock, "Today", dt.datetime(2026, 3, 4, 9, 0, tzinfo=dt.UTC))
    await _finished(session, ctx, clock, "First day in", dt.datetime(2026, 2, 26, 0, 0, tzinfo=dt.UTC))
    await _finished(session, ctx, clock, "Just before", dt.datetime(2026, 2, 25, 23, 59, tzinfo=dt.UTC))
    await _finished(session, ctx, clock, "Dropped", dt.datetime(2026, 3, 3, 9, 0, tzinfo=dt.UTC), status=S.cancelled)

    stats = await service.stats(session, ctx)

    assert stats.completed_last_7_days == 2
    assert stats.by_status["done"] == 3


async def test_the_last_seven_days_are_the_viewers(session, ctx, clock):
    # 20:00 UTC on 25 February is already 26 February in Kolkata.
    await _finished(session, ctx, clock, "Late evening", dt.datetime(2026, 2, 25, 20, 0, tzinfo=dt.UTC))

    in_utc = await service.stats(session, ctx)
    in_kolkata = await service.stats(session, dataclasses.replace(ctx, timezone=ZoneInfo("Asia/Kolkata")))

    assert (in_utc.completed_last_7_days, in_kolkata.completed_last_7_days) == (0, 1)


async def test_blocked_tasks_are_counted(session, ctx):
    for title in ("Design", "Build", "Ship"):
        await service.create_task(session, ctx, TaskCreate(project="WEB", title=title))
    await service.add_dependency(session, ctx, "WEB-2", blocked_by="WEB-1")
    await service.add_dependency(session, ctx, "WEB-3", blocked_by="WEB-1")
    await service.update_task(session, ctx, "WEB-3", TaskUpdate(status=S.cancelled))  # Closed: not counted

    assert (await service.stats(session, ctx)).blocked == 1


async def test_stats_can_be_scoped_to_one_project(session, ctx, clock):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Web", tags=["site"]))
    await service.create_task(session, ctx, TaskCreate(project="OPS", title="Ops", tags=["infra"], priority="high"))
    await _finished(session, ctx, clock, "Ops done", dt.datetime(2026, 3, 3, 9, 0, tzinfo=dt.UTC), project="OPS")

    ops = await service.stats(session, ctx, project="ops")

    assert (ops.total, ops.open, ops.completed_last_7_days) == (2, 1, 1)
    assert ops.by_priority["high"] == 1
    assert ops.top_tags == {"infra": 1}
    assert (await service.stats(session, ctx)).total == 3


async def test_archived_tasks_and_projects_are_left_out(session, ctx, clock, as_bo):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Shelved", assignees=[as_bo.actor.id]))
    await service.archive_task(session, ctx, "WEB-1")
    await _finished(session, ctx, clock, "Old ops", dt.datetime(2026, 3, 3, 9, 0, tzinfo=dt.UTC), project="OPS")
    await service.archive_project(session, ctx, "OPS")

    stats = await service.stats(session, ctx)

    assert (stats.total, stats.completed_last_7_days, stats.by_assignee) == (0, 0, [])


async def test_overdue_and_due_today_follow_the_viewers_timezone_overall_and_per_assignee(session, ctx, clock):
    # 20:00 UTC on 4 March is already 5 March in Kolkata.
    clock.current = dt.datetime(2026, 3, 4, 20, 0, tzinfo=dt.UTC)
    for day in (4, 5):
        await service.create_task(
            session, ctx, TaskCreate(project="WEB", title=f"Due {day} March", due_date=dt.date(2026, 3, day), assignees=[ctx.actor.id])
        )

    in_utc = await service.stats(session, ctx)
    in_kolkata = await service.stats(session, dataclasses.replace(ctx, timezone=ZoneInfo("Asia/Kolkata")))

    assert (in_utc.overdue, in_utc.due_today, in_utc.by_assignee[0].overdue) == (0, 1, 0)
    assert (in_kolkata.overdue, in_kolkata.due_today, in_kolkata.by_assignee[0].overdue) == (1, 1, 1)


async def test_counts_by_status_and_priority_cover_every_value(session, ctx):
    for status, priority in [(S.backlog, "low"), (S.in_review, "urgent"), (S.in_review, "urgent"), (S.cancelled, "none")]:
        await service.create_task(session, ctx, TaskCreate(project="WEB", title="x", status=status, priority=priority))

    stats = await service.stats(session, ctx)

    assert stats.by_status == {"backlog": 1, "todo": 0, "in_progress": 0, "in_review": 2, "done": 0, "cancelled": 1}
    assert stats.by_priority == {"urgent": 2, "high": 0, "medium": 0, "low": 1, "none": 1}


async def test_archived_blockers_and_archived_blocked_tasks_dont_count_as_blocked(session, ctx):
    for title in ("Blocker", "Blocked", "Other blocker", "Shelved but blocked"):
        await service.create_task(session, ctx, TaskCreate(project="WEB", title=title))
    await service.add_dependency(session, ctx, "WEB-2", blocked_by="WEB-1")
    await service.add_dependency(session, ctx, "WEB-4", blocked_by="WEB-3")
    assert (await service.stats(session, ctx)).blocked == 2

    await service.archive_task(session, ctx, "WEB-1")  # an archived blocker blocks nothing
    await service.archive_task(session, ctx, "WEB-4")  # an archived Task isn't counted at all

    assert (await service.stats(session, ctx)).blocked == 0
