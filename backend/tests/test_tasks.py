"""Task behaviour, driven through the service layer."""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app import service
from app.models import TaskPriority, TaskStatus
from app.schemas import TaskCreate, TaskFilters, TaskUpdate


@pytest.fixture
def ctx(as_ana):
    """Every Task change needs an Actor: these tests act as Ana."""
    return as_ana


async def test_a_task_created_as_done_is_completed_at_the_context_clock_time(session, ctx, clock):
    created = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Log the call", status=TaskStatus.done)
    )

    task = await service.get_task(session, ctx, created.id)
    assert task.status is TaskStatus.done
    assert task.completed_at == clock.now()


async def test_overdue_and_due_today_are_counted_on_the_context_clock(session, ctx):
    # The fixed clock reads 2026-03-04.
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Late", due_date=dt.date(2026, 3, 3)))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Now", due_date=dt.date(2026, 3, 4)))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Later", due_date=dt.date(2026, 3, 5)))
    await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Late but finished", status=TaskStatus.done, due_date=dt.date(2026, 3, 1))
    )

    stats = await service.stats(session, ctx)

    assert (stats.overdue, stats.due_today) == (1, 1)


async def test_today_is_read_in_the_context_timezone(session, ctx, clock):
    # 20:00 UTC on 4 March is already 01:30 on 5 March in Kolkata.
    clock.current = dt.datetime(2026, 3, 4, 20, 0, tzinfo=dt.UTC)
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Due the 4th", due_date=dt.date(2026, 3, 4)))

    in_utc = await service.stats(session, ctx)
    in_kolkata = await service.stats(session, dataclasses.replace(ctx, timezone=ZoneInfo("Asia/Kolkata")))

    assert (in_utc.overdue, in_utc.due_today) == (0, 1)
    assert (in_kolkata.overdue, in_kolkata.due_today) == (1, 0)


async def test_an_update_changes_only_the_fields_it_names(session, ctx):
    created = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Draft", description="Keep me", tags=["writing"])
    )

    await service.update_task(session, ctx, created.id, TaskUpdate(title="Draft v2"))

    task = await service.get_task(session, ctx, created.id)
    assert (task.title, task.description, task.tags) == ("Draft v2", "Keep me", ["writing"])


async def test_naming_a_field_as_null_clears_it(session, ctx):
    created = await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="Call", description="Old detail", due_date=dt.date(2026, 3, 9))
    )

    await service.update_task(session, ctx, created.id, TaskUpdate(description=None, description_version=0, due_date=None))

    task = await service.get_task(session, ctx, created.id)
    assert (task.description, task.due_date) == (None, None)


async def test_moving_a_task_to_done_completes_it_at_the_context_clock_time(session, ctx, clock):
    created = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Ship"))

    await service.update_task(session, ctx, created.id, TaskUpdate(status=TaskStatus.done))

    task = await service.get_task(session, ctx, created.id)
    assert task.completed_at == clock.now()


async def test_leaving_done_clears_the_completion_time(session, ctx):
    created = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Ship", status=TaskStatus.done))

    await service.update_task(session, ctx, created.id, TaskUpdate(status=TaskStatus.todo))

    task = await service.get_task(session, ctx, created.id)
    assert task.completed_at is None


async def test_an_unknown_id_is_not_found(session, ctx):
    with pytest.raises(service.TaskNotFound):
        await service.get_task(session, ctx, uuid.uuid4())


async def test_filters_narrow_the_list(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="A", priority=TaskPriority.high, tags=["Work"]))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="B", priority=TaskPriority.low, tags=["home"]))
    await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="C", status=TaskStatus.done, priority=TaskPriority.high, tags=["work"])
    )

    async def titles(**filters) -> list[str]:
        return sorted(t.title for t in await service.list_tasks(session, ctx, TaskFilters(**filters)))

    assert await titles(priority=TaskPriority.high) == ["A", "C"]
    assert await titles(tag="WORK") == ["A", "C"]
    assert await titles(closed=False) == ["A", "B"]
    assert await titles(status=TaskStatus.done) == ["C"]
    assert await service.count_tasks(session, ctx, TaskFilters(tag="work")) == 2


async def test_search_ranks_title_matches_above_tags_above_description(session, ctx):
    for title, tags, description in [
        ("Mentions it", [], "prepare the demo"),
        ("Tagged", ["demo-day"], None),
        ("Exact tag", ["demo"], None),
        ("Run the demo", [], None),
        ("Demo prep", [], None),
        ("Demo", [], None),
        ("Unrelated", [], None),
    ]:
        await service.create_task(session, ctx, TaskCreate(project="WEB", title=title, tags=tags, description=description))

    found = await service.list_tasks(session, ctx, TaskFilters(search="demo"))

    assert [t.title for t in found] == [
        "Demo", "Demo prep", "Run the demo", "Exact tag", "Tagged", "Mentions it",
    ]


async def test_search_treats_wildcards_as_plain_characters(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Cut costs 50%"))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Cut costs 500"))

    found = await service.list_tasks(session, ctx, TaskFilters(search="50%"))

    assert [t.title for t in found] == ["Cut costs 50%"]


async def test_stats_count_by_status_priority_and_tag(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="A", tags=["x", "y"]))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="B", status=TaskStatus.in_progress, tags=["x"]))
    await service.create_task(
        session, ctx, TaskCreate(project="WEB", title="C", status=TaskStatus.done, priority=TaskPriority.high)
    )

    stats = await service.stats(session, ctx)

    assert (stats.total, stats.open) == (3, 2)
    assert (stats.by_status["todo"], stats.by_status["in_progress"], stats.by_status["done"]) == (1, 1, 1)
    assert stats.by_priority == {"urgent": 0, "high": 1, "medium": 0, "low": 0, "none": 2}
    assert stats.top_tags == {"x": 2, "y": 1}


@pytest.mark.parametrize("field", ["title", "status", "priority"])
def test_a_field_that_always_has_a_value_cannot_be_set_to_null(field):
    with pytest.raises(ValidationError, match="can't be cleared"):
        TaskUpdate(**{field: None})
