"""My tasks: a Member's Open, non-Archived Tasks and Subtasks, grouped by when they're due."""

from __future__ import annotations

import dataclasses
import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from app import service
from app.models import TaskStatus
from app.schemas import ProjectCreate, TaskCreate


@pytest.fixture
def ctx(as_ana):
    return as_ana


GROUPS = ("overdue", "due_today", "upcoming", "no_date")


def _groups(mine) -> dict[str, list[str]]:
    return {group: [task.title for task in getattr(mine, group)] for group in GROUPS}


async def _task(session, ctx, title, *, due=None, assign=True, project="WEB", **fields):
    assignees = [ctx.actor.id] if assign else []
    return await service.create_task(
        session, ctx, TaskCreate(project=project, title=title, due_date=due, assignees=assignees, **fields)
    )


async def test_my_tasks_are_grouped_by_when_they_are_due(session, ctx):
    # The fixed clock reads 2026-03-04 10:00 UTC; Ana is in UTC.
    await _task(session, ctx, "Late", due=dt.date(2026, 3, 3))
    await _task(session, ctx, "Now", due=dt.date(2026, 3, 4))
    await _task(session, ctx, "Next week", due=dt.date(2026, 3, 11))
    await _task(session, ctx, "Tomorrow", due=dt.date(2026, 3, 5))
    await _task(session, ctx, "Whenever")

    mine = await service.my_tasks(session, ctx)

    assert _groups(mine) == {
        "overdue": ["Late"],
        "due_today": ["Now"],
        "upcoming": ["Tomorrow", "Next week"],
        "no_date": ["Whenever"],
    }


async def test_my_tasks_are_the_open_unarchived_tasks_i_am_an_assignee_of_in_every_project(session, ctx, as_bo):
    await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))
    await service.create_project(session, ctx, ProjectCreate(name="Old", key="OLD"))
    await _task(session, ctx, "Mine here")
    await _task(session, ctx, "Mine there", project="OPS")
    parent = await _task(session, ctx, "Someone else's parent", assign=False)
    await service.create_task(session, ctx, TaskCreate(parent=str(parent.id), title="My subtask", assignees=[ctx.actor.id]))
    await _task(session, ctx, "Created but not assigned", assign=False)
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Bo's", assignees=[as_bo.actor.id]))
    await _task(session, ctx, "Finished", status=TaskStatus.done)
    await _task(session, ctx, "Dropped", status=TaskStatus.cancelled)
    shelved = await _task(session, ctx, "Shelved")
    await service.archive_task(session, ctx, shelved.id)
    await _task(session, ctx, "In an archived project", project="OLD")
    await service.archive_project(session, ctx, "OLD")

    mine = await service.my_tasks(session, ctx)

    assert sorted(_groups(mine)["no_date"]) == ["Mine here", "Mine there", "My subtask"]


async def test_what_counts_as_today_follows_the_members_timezone(session, ctx, clock):
    # 20:00 UTC on 4 March is already 01:30 on 5 March in Kolkata.
    clock.current = dt.datetime(2026, 3, 4, 20, 0, tzinfo=dt.UTC)
    for day in (3, 4, 5):
        await _task(session, ctx, f"Due {day} March", due=dt.date(2026, 3, day))

    in_utc = await service.my_tasks(session, ctx)
    in_kolkata = await service.my_tasks(session, dataclasses.replace(ctx, timezone=ZoneInfo("Asia/Kolkata")))

    assert _groups(in_utc) == {
        "overdue": ["Due 3 March"],
        "due_today": ["Due 4 March"],
        "upcoming": ["Due 5 March"],
        "no_date": [],
    }
    assert _groups(in_kolkata) == {
        "overdue": ["Due 3 March", "Due 4 March"],
        "due_today": ["Due 5 March"],
        "upcoming": [],
        "no_date": [],
    }
    assert (in_utc.today, in_kolkata.today) == (dt.date(2026, 3, 4), dt.date(2026, 3, 5))


async def test_overdue_comes_oldest_first_and_otherwise_in_the_computed_order(session, ctx):
    await _task(session, ctx, "A week late", due=dt.date(2026, 2, 25))
    await _task(session, ctx, "A day late, urgent", due=dt.date(2026, 3, 3), priority="urgent")
    await _task(session, ctx, "Low", priority="low")
    await _task(session, ctx, "Urgent", priority="urgent")

    groups = _groups(await service.my_tasks(session, ctx))

    assert groups["overdue"] == ["A week late", "A day late, urgent"]
    assert groups["no_date"] == ["Urgent", "Low"]
