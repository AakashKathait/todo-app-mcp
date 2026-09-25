"""Every committed change to a Task is announced, so open browsers can refetch."""

from __future__ import annotations

import uuid

import pytest

from app import service
from app.schemas import TaskCreate, TaskUpdate


@pytest.fixture
def ctx(as_ana):
    """Every Task change needs an Actor: these tests act as Ana."""
    return as_ana


async def test_creating_a_task_announces_it(session, ctx, publisher):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Draft"))

    assert publisher.announced == [{task.id}]


async def test_updating_a_task_announces_it(session, ctx, publisher):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Draft"))
    publisher.announced.clear()

    await service.update_task(session, ctx, task.id, TaskUpdate(title="Draft v2"))

    assert publisher.announced == [{task.id}]


async def test_deleting_a_task_announces_it(session, ctx, publisher):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Draft"))
    publisher.announced.clear()

    await service.delete_task(session, ctx, task.id)

    assert publisher.announced == [{task.id}]


async def test_a_failed_write_announces_nothing(session, ctx, publisher):
    with pytest.raises(service.TaskNotFound):
        await service.update_task(session, ctx, uuid.uuid4(), TaskUpdate(title="Nope"))

    assert publisher.announced == []


async def test_reading_announces_nothing(session, ctx, publisher):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Draft"))
    publisher.announced.clear()

    await service.get_task(session, ctx, task.id)
    await service.stats(session, ctx)

    assert publisher.announced == []
