"""Checklist items: tick-box items inside a Task, in order, and Promoting one to a Subtask."""

from __future__ import annotations

import datetime as dt
import uuid

import pytest
from pydantic import ValidationError

from app import service
from app.models import TaskStatus
from app.schemas import ChecklistChange, TaskCreate, TaskUpdate


@pytest.fixture
async def ctx(session, as_ana):
    """Ana, with a Task WEB-1 to put steps in."""
    await service.create_task(session, as_ana, TaskCreate(project="WEB", title="Launch"))
    return as_ana


def _add(text: str, position: int | None = None) -> ChecklistChange:
    return ChecklistChange(op="add", text=text, position=position)


def _items(task) -> list[tuple[str, bool]]:
    return [(item.text, item.checked) for item in task.checklist]


async def _checklist(session, ctx, *changes: ChecklistChange):
    return await service.set_checklist(session, ctx, "WEB-1", list(changes))


async def test_items_are_added_in_order_unchecked(session, ctx):
    task = await _checklist(session, ctx, _add("Draft"), _add("Review"), _add("Publish"))

    assert _items(task) == [("Draft", False), ("Review", False), ("Publish", False)]
    assert [item.position for item in task.checklist] == [0, 1, 2]


async def test_an_item_can_be_added_at_a_position(session, ctx):
    await _checklist(session, ctx, _add("Draft"), _add("Publish"))

    task = await _checklist(session, ctx, _add("Review", position=1))

    assert [text for text, _ in _items(task)] == ["Draft", "Review", "Publish"]


async def test_items_can_be_edited_checked_unchecked_and_removed(session, ctx):
    draft, review, publish = (await _checklist(session, ctx, _add("Draft"), _add("Review"), _add("Publish"))).checklist

    task = await _checklist(
        session,
        ctx,
        ChecklistChange(op="edit", id=draft.id, text="Draft the post"),
        ChecklistChange(op="check", id=draft.id),
        ChecklistChange(op="check", id=review.id),
        ChecklistChange(op="uncheck", id=review.id),
        ChecklistChange(op="remove", id=publish.id),
    )

    assert _items(task) == [("Draft the post", True), ("Review", False)]


async def test_reordering_moves_an_item_and_keeps_the_rest_in_order(session, ctx):
    a, b, c, d = (await _checklist(session, ctx, *(_add(t) for t in "ABCD"))).checklist

    to_front = await _checklist(session, ctx, ChecklistChange(op="move", id=c.id, position=0))
    assert [text for text, _ in _items(to_front)] == ["C", "A", "B", "D"]

    to_end = await _checklist(session, ctx, ChecklistChange(op="move", id=a.id, position=99))
    assert [text for text, _ in _items(to_end)] == ["C", "B", "D", "A"]
    assert [item.position for item in to_end.checklist] == [0, 1, 2, 3]


async def test_several_changes_apply_all_or_none(session, ctx):
    await _checklist(session, ctx, _add("Draft"))

    with pytest.raises(service.ChecklistItemNotFound):
        await _checklist(session, ctx, _add("Review"), ChecklistChange(op="check", id=uuid.uuid4()))

    assert _items(await service.get_task(session, ctx, "WEB-1")) == [("Draft", False)]


@pytest.mark.parametrize(
    "fields",
    [{"op": "add"}, {"op": "edit", "id": uuid.uuid4()}, {"op": "check"}, {"op": "move", "id": uuid.uuid4()}],
)
def test_a_change_must_carry_what_its_op_needs(fields):
    with pytest.raises(ValidationError):
        ChecklistChange(**fields)


async def test_checklist_changes_appear_in_activity_merged(session, ctx, clock):
    await _checklist(session, ctx, _add("Draft"))
    clock.current += dt.timedelta(minutes=2)
    await _checklist(session, ctx, _add("Review"))

    changes = [(e.field, e.before, e.after) for e in (await service.task_activity(session, ctx, "WEB-1"))][:-1]
    assert changes == [("checklist", [], ["[ ] Draft", "[ ] Review"])]


async def test_promoting_an_item_makes_it_a_subtask(session, ctx):
    (item,) = (await _checklist(session, ctx, _add("Write the press release"))).checklist

    subtask = await service.promote_checklist_item(session, ctx, item.id)

    assert (subtask.identifier, subtask.title, subtask.parent.identifier) == ("WEB-2", "Write the press release", "WEB-1")
    parent = await service.get_task(session, ctx, "WEB-1")
    assert (parent.checklist, [s.identifier for s in parent.subtasks]) == ([], ["WEB-2"])


async def test_promoting_on_a_subtask_is_refused(session, ctx):
    await service.create_task(session, ctx, TaskCreate(parent="WEB-1", title="Subtask"))
    (item,) = (await service.set_checklist(session, ctx, "WEB-2", [_add("Step")])).checklist

    with pytest.raises(service.RuleViolated, match="subtask"):
        await service.promote_checklist_item(session, ctx, item.id)

    assert [i.text for i in (await service.get_task(session, ctx, "WEB-2")).checklist] == ["Step"]


async def test_promoting_on_a_done_task_is_refused(session, ctx):
    (item,) = (await _checklist(session, ctx, _add("Late step"))).checklist
    await service.update_task(session, ctx, "WEB-1", TaskUpdate(status=TaskStatus.done))

    with pytest.raises(service.RuleViolated, match="reopen WEB-1 first"):
        await service.promote_checklist_item(session, ctx, item.id)


async def test_a_checklist_in_an_archived_project_is_read_only(session, ctx):
    await service.archive_project(session, ctx, "WEB")

    with pytest.raises(service.ProjectArchived):
        await _checklist(session, ctx, _add("Too late"))


async def test_a_change_that_fails_after_others_worked_leaves_everything_as_it_was(session, ctx):
    (draft,) = (await _checklist(session, ctx, _add("Draft"))).checklist

    with pytest.raises(service.ChecklistItemNotFound):
        await _checklist(
            session,
            ctx,
            ChecklistChange(op="edit", id=draft.id, text="Draft v2"),
            ChecklistChange(op="remove", id=draft.id),
            ChecklistChange(op="check", id=draft.id),  # gone by now
        )

    assert _items(await service.get_task(session, ctx, "WEB-1")) == [("Draft", False)]
