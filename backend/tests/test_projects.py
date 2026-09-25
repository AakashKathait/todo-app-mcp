"""Projects, Project keys and Task identifiers."""

from __future__ import annotations

import asyncio
import dataclasses
import uuid

import pytest
from pydantic import ValidationError

from app import db, service
from app.schemas import Identity, InvitationCreate, JoinRequest, ProjectCreate, TaskCreate, TaskFilters, TaskUpdate


@pytest.fixture
def ctx(as_ana):
    """Ana, with the Project "Website" (WEB) already created."""
    return as_ana


async def test_projects_are_listed_by_name_with_their_keys(session, ctx):
    await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS", description="Keeping the lights on"))

    projects = await service.list_projects(session, ctx)

    assert [(p.name, p.key, p.description) for p in projects] == [
        ("Operations", "OPS", "Keeping the lights on"),
        ("Website", "WEB", None),
    ]


async def test_any_member_can_create_a_project(session, ctx):
    await service.invite(session, ctx, InvitationCreate(email="bo@example.com"))
    bo = await service.join(
        session, ctx, Identity(auth_user_id=uuid.uuid4(), email="bo@example.com"), JoinRequest(display_name="Bo")
    )

    project = await service.create_project(session, dataclasses.replace(ctx, actor=bo), ProjectCreate(name="Ops", key="OPS"))

    assert project.key == "OPS"


async def test_a_key_is_stored_in_uppercase(session, ctx):
    project = await service.create_project(session, ctx, ProjectCreate(name="Operations", key=" ops "))

    assert project.key == "OPS"


@pytest.mark.parametrize("key", ["W", "WEBSITE", "W3B", "WE B", ""])
def test_a_key_must_be_two_to_five_letters(key):
    with pytest.raises(ValidationError, match="2–5 letters"):
        ProjectCreate(name="Anything", key=key)


async def test_a_key_already_in_use_is_refused(session, ctx):
    with pytest.raises(service.ProjectKeyTaken, match="WEB is already the key of Website"):
        await service.create_project(session, ctx, ProjectCreate(name="Web app", key="web"))


async def test_creating_a_project_announces_it(session, ctx, publisher):
    project = await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))

    assert publisher.announced_projects == [{project.id}]


async def test_each_new_task_takes_the_next_number_in_its_project(session, ctx):
    await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))

    created = [
        await service.create_task(session, ctx, TaskCreate(project=project, title=title))
        for project, title in [("WEB", "a"), ("WEB", "b"), ("OPS", "c"), ("WEB", "d")]
    ]

    assert [t.identifier for t in created] == ["WEB-1", "WEB-2", "OPS-1", "WEB-3"]


async def test_numbers_are_never_reused(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="a"))
    second = await service.create_task(session, ctx, TaskCreate(project="WEB", title="b"))
    await service.delete_task(session, ctx, second.id)

    third = await service.create_task(session, ctx, TaskCreate(project="WEB", title="c"))

    assert third.identifier == "WEB-3"


async def test_numbers_stay_unique_when_tasks_are_created_at_the_same_moment(ctx):
    async def create(title: str) -> str:
        async with db.session_scope() as own_session:
            task = await service.create_task(own_session, ctx, TaskCreate(project="WEB", title=title))
            return task.identifier

    identifiers = await asyncio.gather(*(create(f"at once {n}") for n in range(4)))

    assert sorted(identifiers) == ["WEB-1", "WEB-2", "WEB-3", "WEB-4"]


def test_a_task_cannot_be_created_without_a_project():
    with pytest.raises(ValidationError, match="project"):
        TaskCreate(title="Floating")


async def test_a_task_in_an_unknown_project_is_refused(session, ctx):
    with pytest.raises(service.ProjectNotFound, match="NOPE"):
        await service.create_task(session, ctx, TaskCreate(project="NOPE", title="Lost"))


async def test_a_project_can_be_named_by_its_id(session, ctx):
    project = await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))

    task = await service.create_task(session, ctx, TaskCreate(project=str(project.id), title="By id"))

    assert task.identifier == "OPS-1"


async def test_a_task_can_be_fetched_and_updated_by_its_identifier(session, ctx):
    created = await service.create_task(session, ctx, TaskCreate(project="WEB", title="Fix login"))

    await service.update_task(session, ctx, "web-1", TaskUpdate(title="Fix the login page"))
    fetched = await service.get_task(session, ctx, "WEB-1")

    assert (fetched.id, fetched.title) == (created.id, "Fix the login page")
    assert [e.kind.value for e in await service.task_activity(session, ctx, "WEB-1")] == ["changed", "created"]


@pytest.mark.parametrize("ref", ["WEB-9", "OPS-1", "WEB", "not an identifier", str(uuid.uuid4())])
async def test_an_identifier_that_matches_nothing_is_not_found(session, ctx, ref):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Only one"))

    with pytest.raises(service.TaskNotFound, match=ref):
        await service.get_task(session, ctx, ref)


async def test_searching_an_identifier_puts_that_task_first(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="WEB-2"))  # WEB-1, titled like WEB-2
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Fix login"))  # WEB-2
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Follow up on WEB-2"))  # WEB-3

    found = await service.list_tasks(session, ctx, TaskFilters(search="web-2"))

    assert [t.identifier for t in found] == ["WEB-2", "WEB-1", "WEB-3"]


async def test_lists_can_be_narrowed_to_one_project(session, ctx):
    await service.create_project(session, ctx, ProjectCreate(name="Operations", key="OPS"))
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Website work"))
    await service.create_task(session, ctx, TaskCreate(project="OPS", title="Ops work"))

    found = await service.list_tasks(session, ctx, TaskFilters(project="ops"))

    assert [t.title for t in found] == ["Ops work"]
    assert await service.count_tasks(session, ctx, TaskFilters(project="OPS")) == 1


async def test_narrowing_to_an_unknown_project_is_refused(session, ctx):
    with pytest.raises(service.ProjectNotFound):
        await service.list_tasks(session, ctx, TaskFilters(project="NOPE"))


async def test_an_identifier_with_a_huge_number_is_just_not_found(session, ctx):
    await service.create_task(session, ctx, TaskCreate(project="WEB", title="Only one"))

    with pytest.raises(service.TaskNotFound):
        await service.get_task(session, ctx, "WEB-99999999999")
    assert await service.list_tasks(session, ctx, TaskFilters(search="WEB-99999999999")) == []
