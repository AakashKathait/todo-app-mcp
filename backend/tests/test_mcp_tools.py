"""The MCP tools, called the way a client calls them — thin checks only.

The rules themselves are covered at the service layer. These check that
arguments reach the service intact, that tools act as the connected Member,
that expected failures come back as text Claude can act on, and that `today`
is the connected Member's.

Each test opens its own client: the connection's task group has to be entered
and exited in the same task, which a fixture can't guarantee. For the same
reason the "connected as" identity is set inside each test.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from mcp import Client
from mcp.server.auth.middleware.auth_context import auth_context_var
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken

from app import service
from app.context import Source, make_context
from app.mcp_server import mcp
from app.schemas import (
    CommentCreate,
    Identity,
    InvitationCreate,
    JoinRequest,
    ProjectCreate,
    ProjectUpdate,
    TaskCreate,
)


def _text(result) -> str:
    return " ".join(block.text for block in result.content if getattr(block, "text", None))


@contextmanager
def connected_as(auth_user_id: uuid.UUID) -> Iterator[None]:
    """What the MCP auth gate leaves behind after checking a Member's token."""
    token = AccessToken(token="test", client_id="claude", scopes=[], subject=str(auth_user_id))
    reset = auth_context_var.set(AuthenticatedUser(token))
    try:
        yield
    finally:
        auth_context_var.reset(reset)


async def _member(session, ctx, timezone: str = "UTC") -> uuid.UUID:
    """Ana, the first Admin, with a Project "Website" (WEB) to put Tasks in."""
    identity = Identity(auth_user_id=uuid.uuid4(), email="ana@example.com")
    ana = await service.join(session, ctx, identity, JoinRequest(display_name="Ana", timezone=timezone))
    await service.create_project(session, make_context(Source.web, actor=ana), ProjectCreate(name="Website", key="WEB"))
    return identity.auth_user_id


async def test_create_task_returns_the_task_and_todays_date(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            result = await claude.call_tool(
                "create_task", {"project": "WEB", "title": "Rehearse the demo", "due_date": "2026-03-06", "tags": ["Demo"]}
            )

    assert not result.is_error, _text(result)
    body = result.structured_content
    assert body["task"]["title"] == "Rehearse the demo"
    assert body["task"]["tags"] == ["demo"]
    assert body["task"]["priority"] == "none"
    assert body["today"] == "2026-03-04"


async def test_today_is_the_connected_members_today(session, ctx, clock):
    ana = await _member(session, ctx, timezone="America/Los_Angeles")
    # 03:00 UTC on 5 March is still the evening of 4 March in Los Angeles —
    # a different date from UTC's, and from most servers'.
    clock.current = dt.datetime(2026, 3, 5, 3, 0, tzinfo=dt.UTC)

    with connected_as(ana):
        async with Client(mcp) as claude:
            result = await claude.call_tool("task_stats", {})

    assert not result.is_error, _text(result)
    assert result.structured_content["today"] == "2026-03-04"


async def test_without_a_connected_member_tools_are_refused(session, ctx):
    async with Client(mcp) as claude:
        result = await claude.call_tool("list_tasks", {})

    assert result.is_error
    assert "sign in" in _text(result).lower()


async def test_someone_who_is_not_a_member_is_refused(session, ctx):
    with connected_as(uuid.uuid4()):
        async with Client(mcp) as claude:
            result = await claude.call_tool("list_tasks", {})

    assert result.is_error
    assert "not a member" in _text(result)


async def test_get_task_shows_recent_activity_made_through_claude(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            created = await claude.call_tool("create_task", {"project": "WEB", "title": "Book the venue"})
            task_id = created.structured_content["task"]["id"]
            await claude.call_tool("update_task", {"task": task_id, "status": "in_progress"})
            result = await claude.call_tool("get_task", {"task": task_id})

    assert not result.is_error, _text(result)
    activity = result.structured_content["activity"]
    assert [(e["kind"], e["field"], e["actor"]["display_name"], e["source"]) for e in activity] == [
        ("changed", "status", "Ana", "claude"),
        ("created", None, "Ana", "claude"),
    ]


async def test_a_deactivated_member_is_refused(session, ctx):
    ana = await _member(session, ctx)
    as_ana = make_context(Source.web, actor=await service.member_for(session, ctx, ana))
    await service.invite(session, as_ana, InvitationCreate(email="bo@example.com"))
    bo = Identity(auth_user_id=uuid.uuid4(), email="bo@example.com")
    member = await service.join(session, ctx, bo, JoinRequest(display_name="Bo"))
    await service.deactivate(session, as_ana, member.id)

    with connected_as(bo.auth_user_id):
        async with Client(mcp) as claude:
            result = await claude.call_tool("list_tasks", {})

    assert result.is_error
    assert "deactivated" in _text(result)


async def test_an_unknown_id_comes_back_as_an_error_claude_can_recover_from(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            result = await claude.call_tool("get_task", {"task": "WEB-99"})

    assert result.is_error
    assert "WEB-99" in _text(result) and "list_tasks" in _text(result)


async def test_update_task_refuses_a_value_and_a_clear_for_the_same_field(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            created = await claude.call_tool("create_task", {"project": "WEB", "title": "Call the bank"})
            result = await claude.call_tool(
                "update_task",
                {"task": created.structured_content["task"]["identifier"], "due_date": "2026-03-09", "clear": ["due_date"]},
            )

    assert result.is_error
    assert "Contradictory" in _text(result)


async def test_update_task_changes_status(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            created = await claude.call_tool("create_task", {"project": "WEB", "title": "Send the invoice"})
            result = await claude.call_tool(
                "update_task", {"task": created.structured_content["task"]["identifier"], "status": "done"}
            )

    assert not result.is_error, _text(result)
    task = result.structured_content["task"]
    assert task["status"] == "done"
    assert dt.datetime.fromisoformat(task["completed_at"]) == dt.datetime(2026, 3, 4, 10, 0, tzinfo=dt.UTC)


async def test_tasks_are_named_by_their_identifiers(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            created = await claude.call_tool("create_task", {"project": "web", "title": "Fix login"})
            updated = await claude.call_tool("update_task", {"task": "web-1", "priority": "high"})
            fetched = await claude.call_tool("get_task", {"task": "WEB-1"})

    assert created.structured_content["task"]["identifier"] == "WEB-1"
    assert not updated.is_error, _text(updated)
    assert fetched.structured_content["task"]["priority"] == "high"


async def test_create_task_needs_a_project(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            missing = await claude.call_tool("create_task", {"title": "Floating"})
            unknown = await claude.call_tool("create_task", {"project": "NOPE", "title": "Lost"})

    assert missing.is_error and "project" in _text(missing)
    assert unknown.is_error and "list_projects" in _text(unknown)


async def test_projects_can_be_listed_and_created(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            created = await claude.call_tool("create_project", {"name": "Q4 launch", "key": "ql"})
            taken = await claude.call_tool("create_project", {"name": "Web again", "key": "WEB"})
            invalid = await claude.call_tool("create_project", {"name": "Bad", "key": "W3B"})
            listed = await claude.call_tool("list_projects", {})

    assert not created.is_error, _text(created)
    assert taken.is_error and "WEB is already the key of Website" in _text(taken)
    assert invalid.is_error and "2–5 letters" in _text(invalid)
    assert [(p["name"], p["key"]) for p in listed.structured_content["projects"]] == [
        ("Q4 launch", "QL"),
        ("Website", "WEB"),
    ]


async def test_list_tasks_can_be_narrowed_to_a_project(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            await claude.call_tool("create_project", {"name": "Operations", "key": "OPS"})
            await claude.call_tool("create_task", {"project": "WEB", "title": "Website work"})
            await claude.call_tool("create_task", {"project": "OPS", "title": "Ops work"})
            result = await claude.call_tool("list_tasks", {"project": "OPS"})

    assert [t["identifier"] for t in result.structured_content["tasks"]] == ["OPS-1"]


async def test_a_stale_description_edit_tells_claude_to_read_the_task_again(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            await claude.call_tool("create_task", {"project": "WEB", "title": "Spec", "description": "Draft"})
            first = await claude.call_tool("update_task", {"task": "WEB-1", "description": "Mine", "description_version": 0})
            stale = await claude.call_tool("update_task", {"task": "WEB-1", "description": "Also mine", "description_version": 0})
            fresh = await claude.call_tool("get_task", {"task": "WEB-1"})
            retried = await claude.call_tool(
                "update_task",
                {
                    "task": "WEB-1",
                    "description": "Also mine",
                    "description_version": fresh.structured_content["task"]["description_version"],
                },
            )

    assert not first.is_error, _text(first)
    assert stale.is_error and "get_task" in _text(stale) and "WEB-1" in _text(stale)
    assert not retried.is_error, _text(retried)
    assert retried.structured_content["task"]["description"] == "Also mine"


async def test_a_description_edit_without_a_version_is_refused(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            await claude.call_tool("create_task", {"project": "WEB", "title": "Spec"})
            result = await claude.call_tool("update_task", {"task": "WEB-1", "clear": ["description"]})

    assert result.is_error and "description_version" in _text(result)


async def test_claude_can_find_members_and_assign_them(session, ctx):
    ana = await _member(session, ctx)
    as_ana = make_context(Source.web, actor=await service.member_for(session, ctx, ana))
    await service.invite(session, as_ana, InvitationCreate(email="priya@example.com"))
    await service.join(
        session, ctx, Identity(auth_user_id=uuid.uuid4(), email="priya@example.com"), JoinRequest(display_name="Priya")
    )
    await service.invite(session, as_ana, InvitationCreate(email="left@example.com"))
    left = await service.join(
        session, ctx, Identity(auth_user_id=uuid.uuid4(), email="left@example.com"), JoinRequest(display_name="Left")
    )
    await service.deactivate(session, as_ana, left.id)

    with connected_as(ana):
        async with Client(mcp) as claude:
            members = (await claude.call_tool("list_members", {})).structured_content["members"]
            priya = next(m["id"] for m in members if m["display_name"] == "Priya")
            await claude.call_tool("create_task", {"project": "WEB", "title": "Review the copy", "assignees": [priya]})
            assigned = await claude.call_tool("list_tasks", {"assignee": priya})
            cleared = await claude.call_tool("update_task", {"task": "WEB-1", "clear": ["assignees"]})

    assert [(m["display_name"], m["you"]) for m in members] == [("Ana", True), ("Priya", False)]
    assert [t["identifier"] for t in assigned.structured_content["tasks"]] == ["WEB-1"]
    assert assigned.structured_content["tasks"][0]["assignees"][0]["display_name"] == "Priya"
    assert cleared.structured_content["task"]["assignees"] == []


async def test_assigning_someone_unknown_points_claude_at_list_members(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            result = await claude.call_tool(
                "create_task", {"project": "WEB", "title": "Ghost", "assignees": [str(uuid.uuid4())]}
            )

    assert result.is_error and "list_members" in _text(result)


async def test_comments_through_claude_are_marked_and_only_the_authors_can_be_edited(session, ctx):
    ana = await _member(session, ctx)
    as_ana = make_context(Source.web, actor=await service.member_for(session, ctx, ana))
    await service.invite(session, as_ana, InvitationCreate(email="bo@example.com"))
    bo = await service.join(
        session, ctx, Identity(auth_user_id=uuid.uuid4(), email="bo@example.com"), JoinRequest(display_name="Bo")
    )
    await service.create_task(session, as_ana, TaskCreate(project="WEB", title="Pick a venue"))
    bos = await service.add_comment(session, make_context(Source.web, actor=bo), "WEB-1", CommentCreate(body="Bo's idea"))

    with connected_as(ana):
        async with Client(mcp) as claude:
            added = await claude.call_tool("add_comment", {"task": "WEB-1", "body": "Summary: the hall."})
            edited = await claude.call_tool(
                "edit_comment", {"comment_id": added.structured_content["comment"]["id"], "body": "Summary: the hall, Friday."}
            )
            not_mine = await claude.call_tool("edit_comment", {"comment_id": str(bos.id), "body": "Rewritten"})
            fetched = await claude.call_tool("get_task", {"task": "WEB-1"})

    assert not added.is_error, _text(added)
    assert added.structured_content["comment"]["source"] == "claude"
    assert edited.structured_content["comment"]["edited_at"] is not None
    assert not_mine.is_error and "author" in _text(not_mine)
    comments = [
        (e["actor"]["display_name"], e["source"], e["comment"]["body"])
        for e in fetched.structured_content["activity"]
        if e["kind"] == "commented"
    ]
    assert comments == [("Ana", "claude", "Summary: the hall, Friday."), ("Bo", "web", "Bo's idea")]


async def test_claude_can_archive_and_unarchive_a_task(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            await claude.call_tool("create_task", {"project": "WEB", "title": "Old idea"})
            archived = await claude.call_tool("archive_task", {"task": "WEB-1"})
            hidden = await claude.call_tool("list_tasks", {})
            shown = await claude.call_tool("list_tasks", {"archived": True})
            restored = await claude.call_tool("unarchive_task", {"task": "WEB-1"})

    assert archived.structured_content["task"]["archived"] is True
    assert hidden.structured_content["tasks"] == []
    assert [t["identifier"] for t in shown.structured_content["tasks"]] == ["WEB-1"]
    assert restored.structured_content["task"]["archived"] is False


async def test_claude_can_move_a_task_and_its_old_identifiers_keep_working(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            await claude.call_tool("create_project", {"name": "Operations", "key": "OPS"})
            await claude.call_tool("create_task", {"project": "WEB", "title": "Misfiled"})
            moved = await claude.call_tool("update_task", {"task": "WEB-1", "project": "OPS"})
            by_alias = await claude.call_tool("get_task", {"task": "WEB-1"})
            into_nowhere = await claude.call_tool("update_task", {"task": "OPS-1", "project": "NOPE"})

    assert not moved.is_error, _text(moved)
    assert moved.structured_content["task"]["identifier"] == "OPS-1"
    assert by_alias.structured_content["task"]["identifier"] == "OPS-1"
    assert by_alias.structured_content["activity"][0]["field"] == "project"
    assert into_nowhere.is_error and "list_projects" in _text(into_nowhere)


async def test_claude_has_no_way_to_delete_permanently_or_manage_projects(session, ctx):
    async with Client(mcp) as claude:
        tools = {tool.name for tool in (await claude.list_tools()).tools}

    assert not {name for name in tools if "delete" in name}
    assert not tools & {"archive_project", "unarchive_project", "update_project", "rekey_project"}


async def test_identifier_aliases_resolve_for_claude_after_moves_and_a_re_key(session, ctx):
    ana = await _member(session, ctx)
    as_ana = make_context(Source.web, actor=await service.member_for(session, ctx, ana))

    with connected_as(ana):
        async with Client(mcp) as claude:
            await claude.call_tool("create_project", {"name": "Operations", "key": "OPS"})
            await claude.call_tool("create_project", {"name": "Mobile", "key": "MOB"})
            await claude.call_tool("create_task", {"project": "WEB", "title": "Wanderer"})
            await claude.call_tool("update_task", {"task": "WEB-1", "project": "OPS"})
            await claude.call_tool("update_task", {"task": "OPS-1", "project": "MOB"})
            await service.update_project(session, as_ana, "MOB", ProjectUpdate(key="APP"))
            found = [
                (await claude.call_tool("get_task", {"task": ref})).structured_content["task"]["identifier"]
                for ref in ("WEB-1", "OPS-1", "MOB-1", "APP-1")
            ]
            searched = await claude.call_tool("list_tasks", {"search": "ops-1"})

    assert found == ["APP-1"] * 4
    assert searched.structured_content["tasks"][0]["identifier"] == "APP-1"


async def test_claude_can_add_subtasks_and_is_told_which_are_still_open(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            await claude.call_tool("create_task", {"project": "WEB", "title": "Launch"})
            first = await claude.call_tool("create_task", {"parent": "WEB-1", "title": "Write the copy"})
            await claude.call_tool("create_task", {"parent": "WEB-1", "title": "Book the venue", "status": "done"})
            await claude.call_tool("create_task", {"parent": "WEB-1", "title": "Invite people"})
            refused = await claude.call_tool("update_task", {"task": "WEB-1", "status": "done"})
            parent = await claude.call_tool("get_task", {"task": "WEB-1"})

    assert not first.is_error, _text(first)
    assert first.structured_content["task"]["parent"]["identifier"] == "WEB-1"
    assert refused.is_error and "WEB-2, WEB-4" in _text(refused)
    assert [(s["identifier"], s["status"]) for s in parent.structured_content["task"]["subtasks"]] == [
        ("WEB-2", "todo"),
        ("WEB-3", "done"),
        ("WEB-4", "todo"),
    ]


async def test_claude_can_link_tasks_and_is_warned_when_starting_a_blocked_one(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            for title in ("Design", "Build"):
                await claude.call_tool("create_task", {"project": "WEB", "title": title})
            linked = await claude.call_tool("add_dependency", {"task": "WEB-2", "blocked_by": "WEB-1"})
            loop = await claude.call_tool("add_dependency", {"task": "WEB-1", "blocked_by": "WEB-2"})
            started = await claude.call_tool("update_task", {"task": "WEB-2", "status": "in_progress"})
            blocked = await claude.call_tool("list_tasks", {"blocked": True})
            freed = await claude.call_tool("remove_dependency", {"task": "WEB-2", "blocked_by": "WEB-1"})

    assert linked.structured_content["task"]["blocked"] is True
    assert loop.is_error and "WEB-2 → WEB-1 → WEB-2" in _text(loop)
    assert started.structured_content["warning"] == "WEB-2 is Blocked by WEB-1, which is still open."
    assert [t["identifier"] for t in blocked.structured_content["tasks"]] == ["WEB-2"]
    assert freed.structured_content["task"]["blockers"] == []


async def test_claude_changes_a_checklist_in_one_call_all_or_none(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            await claude.call_tool("create_task", {"project": "WEB", "title": "Launch"})
            added = await claude.call_tool(
                "set_checklist",
                {"task": "WEB-1", "changes": [{"op": "add", "text": "Draft"}, {"op": "add", "text": "Publish"}]},
            )
            draft, publish = added.structured_content["task"]["checklist"]
            reordered = await claude.call_tool(
                "set_checklist",
                {"task": "WEB-1", "changes": [{"op": "check", "id": draft["id"]}, {"op": "move", "id": publish["id"], "position": 0}]},
            )
            refused = await claude.call_tool(
                "set_checklist",
                {"task": "WEB-1", "changes": [{"op": "remove", "id": draft["id"]}, {"op": "check", "id": str(uuid.uuid4())}]},
            )
            after = await claude.call_tool("get_task", {"task": "WEB-1"})

    assert [(i["text"], i["checked"]) for i in reordered.structured_content["task"]["checklist"]] == [
        ("Publish", False),
        ("Draft", True),
    ]
    assert refused.is_error and "Nothing was changed" in _text(refused)
    assert len(after.structured_content["task"]["checklist"]) == 2


async def test_claude_can_mention_a_member_in_a_comment(session, ctx):
    ana = await _member(session, ctx)
    as_ana = make_context(Source.web, actor=await service.member_for(session, ctx, ana))
    await service.invite(session, as_ana, InvitationCreate(email="priya@example.com"))
    priya = await service.join(
        session, ctx, Identity(auth_user_id=uuid.uuid4(), email="priya@example.com"), JoinRequest(display_name="Priya")
    )

    with connected_as(ana):
        async with Client(mcp) as claude:
            await claude.call_tool("create_task", {"project": "WEB", "title": "Launch"})
            result = await claude.call_tool(
                "add_comment", {"task": "WEB-1", "body": f"@[Priya]({priya.id}) could you check the copy?"}
            )

    assert not result.is_error, _text(result)
    notified = await service.list_notifications(session, make_context(Source.web, actor=priya))
    assert [(n.kind.value, n.activity.source.value) for n in notified] == [("mentioned", "claude")]


async def test_claude_can_promote_a_checklist_item_but_not_on_a_subtask(session, ctx):
    ana = await _member(session, ctx)

    with connected_as(ana):
        async with Client(mcp) as claude:
            await claude.call_tool("create_task", {"project": "WEB", "title": "Launch"})
            listed = await claude.call_tool("set_checklist", {"task": "WEB-1", "changes": [{"op": "add", "text": "Press release"}]})
            item = listed.structured_content["task"]["checklist"][0]["id"]
            promoted = await claude.call_tool("promote_checklist_item", {"item_id": item})
            sub_list = await claude.call_tool("set_checklist", {"task": "WEB-2", "changes": [{"op": "add", "text": "Quote"}]})
            refused = await claude.call_tool(
                "promote_checklist_item", {"item_id": sub_list.structured_content["task"]["checklist"][0]["id"]}
            )

    assert not promoted.is_error, _text(promoted)
    assert (promoted.structured_content["task"]["identifier"], promoted.structured_content["task"]["title"]) == (
        "WEB-2",
        "Press release",
    )
    assert refused.is_error and "subtask" in _text(refused)


async def test_my_tasks_gives_claude_the_same_groups_as_the_web(session, ctx):
    ana = await _member(session, ctx)
    as_ana = make_context(Source.web, actor=await service.member_for(session, ctx, ana))
    for title, due in [("Late", "2026-03-01"), ("Now", "2026-03-04"), ("Later", "2026-03-10"), ("Someday", None)]:
        await service.create_task(
            session, as_ana, TaskCreate(project="WEB", title=title, due_date=due, assignees=[as_ana.actor.id])
        )
    await service.create_task(session, as_ana, TaskCreate(project="WEB", title="Not mine"))

    with connected_as(ana):
        async with Client(mcp) as claude:
            result = await claude.call_tool("my_tasks", {})

    groups = result.structured_content
    assert groups["today"] == "2026-03-04"
    assert {group: [t["title"] for t in groups[group]] for group in ("overdue", "due_today", "upcoming", "no_date")} == {
        "overdue": ["Late"],
        "due_today": ["Now"],
        "upcoming": ["Later"],
        "no_date": ["Someday"],
    }


async def test_task_stats_can_be_scoped_to_a_project(session, ctx):
    ana = await _member(session, ctx)
    as_ana = make_context(Source.web, actor=await service.member_for(session, ctx, ana))
    await service.create_project(session, as_ana, ProjectCreate(name="Operations", key="OPS"))
    await service.create_task(session, as_ana, TaskCreate(project="WEB", title="Web", assignees=[as_ana.actor.id]))
    await service.create_task(session, as_ana, TaskCreate(project="OPS", title="Ops"))

    with connected_as(ana):
        async with Client(mcp) as claude:
            everything = await claude.call_tool("task_stats", {})
            web = await claude.call_tool("task_stats", {"project": "web"})

    assert (everything.structured_content["project_key"], everything.structured_content["open"]) == (None, 2)
    assert (web.structured_content["project_key"], web.structured_content["open"]) == ("WEB", 1)
    assert [a["open"] for a in web.structured_content["by_assignee"]] == [1]


async def test_plan_my_day_is_built_on_my_tasks_and_keeps_its_focus(session, ctx):
    async with Client(mcp) as claude:
        prompt = await claude.get_prompt("plan_my_day", {"focus": "the launch"})

    text = " ".join(getattr(message.content, "text", "") for message in prompt.messages)
    assert "`my_tasks`" in text and "focus on: the launch" in text
