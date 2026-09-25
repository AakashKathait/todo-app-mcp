"""Two people must never lose Description work to each other."""

from __future__ import annotations

import asyncio

import pytest
from pydantic import ValidationError

from app import db, service
from app.schemas import TaskCreate, TaskUpdate


@pytest.fixture
def ctx(as_ana):
    return as_ana


async def test_an_edit_based_on_the_current_version_succeeds_and_moves_the_version_on(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Spec", description="Draft"))
    read = task.description_version

    edited = await service.update_task(
        session, ctx, task.id, TaskUpdate(description="Draft, revised", description_version=read)
    )

    assert edited.description == "Draft, revised"
    assert edited.description_version == read + 1


async def test_an_edit_based_on_an_older_version_is_refused_as_stale(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Spec", description="Draft"))
    read_by_both = task.description_version
    await service.update_task(session, as_bo, task.id, TaskUpdate(description="Bo's words", description_version=read_by_both))

    with pytest.raises(service.StaleDescription, match="read the task again"):
        await service.update_task(session, ctx, task.id, TaskUpdate(description="Ana's words", description_version=read_by_both))

    assert (await service.get_task(session, ctx, task.id)).description == "Bo's words"


async def test_after_reading_again_the_retry_succeeds(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Spec", description="Draft"))
    await service.update_task(session, as_bo, task.id, TaskUpdate(description="Bo's words", description_version=0))
    with pytest.raises(service.StaleDescription):
        await service.update_task(session, ctx, task.id, TaskUpdate(description="Ana's words", description_version=0))

    fresh = await service.get_task(session, ctx, "WEB-1")
    retried = await service.update_task(
        session, ctx, task.id, TaskUpdate(description=f"{fresh.description}\n\nAna's words", description_version=fresh.description_version)
    )

    assert retried.description == "Bo's words\n\nAna's words"


async def test_clearing_the_description_is_checked_the_same_way(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Spec", description="Draft"))
    await service.update_task(session, as_bo, task.id, TaskUpdate(description="Bo's words", description_version=0))

    with pytest.raises(service.StaleDescription):
        await service.update_task(session, ctx, task.id, TaskUpdate(description=None, description_version=0))


def test_an_edit_that_doesnt_say_which_version_it_was_based_on_is_refused():
    with pytest.raises(ValidationError, match="description_version"):
        TaskUpdate(description="Blind overwrite")
    with pytest.raises(ValidationError, match="description_version"):
        TaskUpdate(description=None)


async def test_two_edits_based_on_the_same_version_at_the_same_moment_cannot_both_win(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Spec", description="Draft"))

    async def edit(who, text):
        async with db.session_scope() as own_session:
            try:
                await service.update_task(own_session, who, task.id, TaskUpdate(description=text, description_version=0))
                return "saved"
            except service.StaleDescription:
                return "stale"

    outcomes = await asyncio.gather(edit(ctx, "Ana's words"), edit(as_bo, "Bo's words"))

    assert sorted(outcomes) == ["saved", "stale"]


async def test_updates_that_dont_touch_the_description_are_never_stale(session, ctx, as_bo):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Spec", description="Draft"))
    await service.update_task(session, as_bo, task.id, TaskUpdate(description="Bo's words", description_version=0))

    # Ana's view is out of date, but she only changes the title: last write wins per field.
    renamed = await service.update_task(session, ctx, task.id, TaskUpdate(title="Spec v2", description_version=0))

    assert (renamed.title, renamed.description) == ("Spec v2", "Bo's words")


async def test_description_edits_appear_in_activity_merged(session, ctx):
    task = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Spec", description="A"))

    first = await service.update_task(session, ctx, task.id, TaskUpdate(description="AB", description_version=0))
    await service.update_task(session, ctx, task.id, TaskUpdate(description="ABC", description_version=first.description_version))

    changes = [(e.field, e.before, e.after) for e in await service.task_activity(session, ctx, task.id)][:-1]
    assert changes == [("description", "A", "ABC")]
