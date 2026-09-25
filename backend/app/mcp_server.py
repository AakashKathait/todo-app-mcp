"""The MCP server Claude connects to.

Every tool here is a thin wrapper over `app.service`, i.e. exactly the code the
Next.js UI drives through the REST API. Claude and the browser are two clients
of one implementation.

Transport is Streamable HTTP, mounted onto the FastAPI app at `/mcp` (see
`app.main`), so a single process serves both the website and the connector.

Claude connects as a Member, over OAuth with Supabase Auth (ADR 0001). The auth
gate (`app.auth.McpAuthGate`) checks the token; every tool then acts as that Member, with
Source = Claude.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.server.auth.provider import AccessToken
from mcp.server.mcpserver import Context as MCPContext
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ResourceError, ToolError
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app import service
from app.config import get_settings
from app.context import Context, Source, make_context
from app.db import session_scope
from app.models import MemberRole, TaskPriority, TaskStatus
from app.schemas import (
    ActivityRead,
    ChecklistChange,
    MyTasksRead,
    CommentCreate,
    CommentRead,
    CommentUpdate,
    ProjectCreate,
    ProjectRead,
    TaskCreate,
    TaskFilters,
    TaskRead,
    TaskStats,
    TaskUpdate,
)

settings = get_settings()

INSTRUCTIONS = """\
Read/write access to the workspace's tasks (the same tasks shown in the web
app). You act as the Member who connected you: changes are recorded as theirs,
made through Claude.

Guidelines:
- Every task lives in a Project and has an identifier such as WEB-42 (the
  Project's key, then a number). Wherever a tool takes a `task`, pass that
  identifier; the task's `id` works too.
- A task that moves to another Project, or whose Project's key changes, gets a
  new identifier; each identifier it had before stays as an Identifier alias
  that every tool still accepts.
- When the user describes a task in words, call `list_tasks` with `search` to
  find its identifier; titles are not unique.
- Creating a task needs a `project`. If the user hasn't made clear which one,
  call `list_projects` and ask them; never guess.
- Comments you post with `add_comment` appear under the user's name, marked as
  written through Claude. Only post one when the user asks you to. You can
  edit only the user's own Comments; comment ids are in `get_task`'s activity.
- To Mention someone in a Comment (they're notified), write @[Their name](member id),
  e.g. @[Priya Shah](0b6f…), with the id from `list_members`. A plain "@Priya"
  notifies nobody.
- To get rid of a task, archive it with `archive_task`; `unarchive_task` brings
  it back. Nothing can be deleted permanently through Claude, and Projects
  can't be archived, renamed or re-keyed here: those are for an admin in the
  web app. Archived tasks are left out of `list_tasks` unless you ask for them.
- A task can have Subtasks (one level: a Subtask can't have its own). Create one
  with `create_task` and `parent`. A parent can't be Done while a Subtask is
  Open; cancelling, moving or archiving a parent does the same to its Subtasks.
- Small tick-box items go in a task's checklist (`set_checklist`); real work that
  needs its own Status or Assignee is better as a Subtask, and
  `promote_checklist_item` turns an item into one.
- Dependencies: `add_dependency` records that a task is blocked by another. A
  task is Blocked while any blocker is Open. Changing a Blocked task's status
  still works, but the result carries a `warning`: pass it on to the user.
- Assignees are Members, passed by id. Call `list_members` to match a name
  ("assign it to Priya"); the entry with `you: true` is the Member you act for.
  If a name matches more than one Member, or none, ask.
- "What's on my plate" and similar mean `my_tasks`: the user's Open work, grouped
  by when it's due. The `plan_my_day` prompt builds a plan for today from it.
  `task_stats` shows how the work is going, for the workspace or one Project.
- Dates are plain ISO dates (YYYY-MM-DD). Every response carries a `today` field —
  resolve "tomorrow", "next Friday" and similar against that, never against your
  own sense of the date.
- `update_task` only changes the fields you pass; omitted fields are left alone.
  To erase a field rather than change it, list it in `clear`, e.g.
  `clear=["due_date"]` to drop a deadline.
- Descriptions are Markdown. To change or clear one, pass the task's
  `description_version` from when you read it. If someone else changed it
  since, the edit is refused: read the task again and redo your edit on the
  current text rather than overwriting theirs.
- Statuses: {statuses}. Any can change to any other with
  `update_task`. Done and Cancelled are Closed; 'cancelled' means it won't be
  done and never counts as completed.
- Priorities: {priorities}. New tasks start at 'none' (not yet
  triaged); only set one when the user says how urgent it is.
- Lists come back in a fixed order: by status ({status_order}),
  then most urgent priority, then soonest due date, then newest.
""".format(
    statuses=", ".join(status.value for status in TaskStatus),
    priorities=", ".join(priority.value for priority in TaskPriority),
    status_order=", ".join(status.value for status in service.STATUS_ORDER),
)

mcp = MCPServer(
    name=settings.mcp_server_name,
    title="Task Manager",
    version="0.1.0",
    instructions=INSTRUCTIONS,
)


# ---------------------------------------------------------------------------
# Tool result shapes
# ---------------------------------------------------------------------------
class TaskList(BaseModel):
    """A page of tasks plus enough context for Claude to reason about dates."""

    today: dt.date
    count: int = Field(description="Number of tasks in this response.")
    total_matching: int = Field(description="Total matching the filter, ignoring limit/offset.")
    tasks: list[TaskRead]


class TaskResult(BaseModel):
    today: dt.date
    task: TaskRead
    message: str
    warning: str | None = Field(
        default=None, description="Set when the change went through but deserves a second look. Tell the user."
    )


class TaskDetail(TaskResult):
    activity: list[ActivityRead] = Field(description="Recent Activity on the task, newest first.")


class StatsResult(TaskStats):
    today: dt.date


class CommentResult(BaseModel):
    today: dt.date
    comment: CommentRead
    message: str


class MemberInfo(BaseModel):
    id: uuid.UUID
    display_name: str
    email: str
    role: MemberRole
    you: bool = Field(description="True for the Member you are connected as.")


class MemberList(BaseModel):
    today: dt.date
    members: list[MemberInfo] = Field(description="Active Members, by name.")


class ProjectList(BaseModel):
    today: dt.date
    projects: list[ProjectRead]


class ProjectResult(BaseModel):
    today: dt.date
    project: ProjectRead
    message: str


TaskArg = Annotated[
    str, Field(description="The task's identifier, e.g. WEB-42 (its id also works).")
]

AssigneeIds = Annotated[
    list[uuid.UUID] | None, Field(description="Member ids from `list_members`.")
]

# Only the nullable fields. Title, status and priority always hold a value.
Clearable = Literal["description", "due_date", "tags", "assignees", "parent"]


def _access_token(mcp_ctx: MCPContext | None) -> AccessToken | None:
    """The token the auth gate accepted for this call.

    Read from the HTTP request that carried the call, so it is always this
    call's caller; the context variable covers calls with no HTTP request
    (in-process clients) and static resources, which get no MCP context.
    """
    request = mcp_ctx.request_context.request if mcp_ctx is not None else None
    user = request.scope.get("user") if request is not None else None
    if isinstance(user, AuthenticatedUser):
        return user.access_token
    return get_access_token()


async def _context(session: AsyncSession, mcp_ctx: MCPContext | None) -> Context:
    """Act as the connected Member, or refuse."""
    token = _access_token(mcp_ctx)
    if token is None or token.subject is None:
        raise ToolError("Sign in first: this connector acts as a Member of the workspace.")
    try:
        member = await service.member_for(session, make_context(Source.claude), uuid.UUID(token.subject))
    except service.NotAMember as exc:
        raise ToolError(str(exc)) from exc
    return make_context(Source.claude, actor=member)


@asynccontextmanager
async def _session() -> AsyncIterator[AsyncSession]:
    """A database session whose failures come back as text Claude can act on.

    Anything other than `ToolError` is reported to the model as a bare
    "Error executing tool <name>", which gives it nothing to recover from — so
    every refusal the service can give is translated here: the common ones
    with a hint about which tool to call next.
    """
    try:
        async with session_scope() as session:
            yield session
    except service.TaskNotFound as exc:
        raise ToolError(
            f"No task matches {exc.ref!r}. Call `list_tasks` with `search` to find its identifier."
        ) from exc
    except service.ProjectNotFound as exc:
        raise ToolError(
            f"No project matches {exc.ref!r}. Call `list_projects` to see the projects and their keys."
        ) from exc
    except service.StaleDescription as exc:
        raise ToolError(
            f"{exc} Call `get_task` for the current description and its description_version, "
            "then retry with that version."
        ) from exc
    except service.MemberNotFound as exc:
        raise ToolError(f"{exc}. Call `list_members` for the Members' ids.") from exc
    except service.ChecklistItemNotFound as exc:
        raise ToolError(f"{exc}. Nothing was changed. Item ids are in the task's `checklist` (see `get_task`).") from exc
    except service.CommentNotFound as exc:
        raise ToolError(f"{exc}. Comment ids are in the activity `get_task` returns.") from exc
    except (service.NotFound, service.NotPermitted, service.RuleViolated) as exc:
        raise ToolError(str(exc)) from exc
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc']) or 'value'}: {err['msg']}"
            for err in exc.errors()
        )
        raise ToolError(f"Those arguments aren't valid — {problems}") from exc


@asynccontextmanager
async def _acting(mcp_ctx: MCPContext | None) -> AsyncIterator[tuple[AsyncSession, Context]]:
    """A session, and a context acting as the connected Member."""
    async with _session() as session:
        yield session, await _context(session, mcp_ctx)


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
@mcp.tool(
    title="List tasks",
    description=(
        "Search and filter the tasks, across every Project or in one. Use this to "
        "find a task's identifier before changing it."
    ),
)
async def list_tasks(
    mcp_ctx: MCPContext,
    project: Annotated[
        str | None, Field(description="Only tasks in this Project: its key (e.g. WEB).")
    ] = None,
    status: Annotated[
        TaskStatus | None, Field(description="Only tasks with this status.")
    ] = None,
    priority: Annotated[
        TaskPriority | None, Field(description="Only tasks at this priority.")
    ] = None,
    assignee: Annotated[
        uuid.UUID | None, Field(description="Only tasks this Member (id from `list_members`) is assigned to.")
    ] = None,
    tag: Annotated[str | None, Field(description="Only tasks carrying this tag.")] = None,
    search: Annotated[
        str | None,
        Field(
            description=(
                "Free-text search over identifiers, titles, tags and description. Best "
                "matches come first: the task whose identifier it is (e.g. WEB-42), then "
                "a task named for the term, then one merely tagged with it, then one "
                "that only mentions it in its description."
            )
        ),
    ] = None,
    due_before: Annotated[
        dt.date | None, Field(description="Only tasks due on or before this date (YYYY-MM-DD).")
    ] = None,
    closed: Annotated[
        bool | None,
        Field(description="false: only Open tasks; true: only Closed (Done or Cancelled) ones; omit for both."),
    ] = None,
    blocked: Annotated[bool | None, Field(description=TaskFilters.model_fields["blocked"].description)] = None,
    archived: Annotated[bool | None, Field(description=TaskFilters.model_fields["archived"].description)] = False,
    limit: Annotated[int, Field(ge=1, le=200, description="Max tasks to return.")] = 50,
) -> TaskList:
    filters = TaskFilters(
        project=project,
        status=status,
        priority=priority,
        assignee=assignee,
        tag=tag,
        search=search,
        due_before=due_before,
        closed=closed,
        blocked=blocked,
        archived=archived,
        limit=limit,
    )
    async with _acting(mcp_ctx) as (session, ctx):
        rows = await service.list_tasks(session, ctx, filters)
        total = await service.count_tasks(session, ctx, filters)

    return TaskList(
        today=ctx.today(),
        count=len(rows),
        total_matching=total,
        tasks=[TaskRead.model_validate(row) for row in rows],
    )


@mcp.tool(
    title="Get task",
    description=(
        "Fetch a single task, with its recent Activity: who changed what, "
        "and whether on the web or through Claude."
    ),
)
async def get_task(mcp_ctx: MCPContext, task: TaskArg) -> TaskDetail:
    async with _acting(mcp_ctx) as (session, ctx):
        found = TaskRead.model_validate(await service.get_task(session, ctx, task))
        activity = [
            ActivityRead.model_validate(entry)
            for entry in await service.task_activity(session, ctx, found.id, limit=service.RECENT_ACTIVITY)
        ]
    return TaskDetail(
        today=ctx.today(), task=found, activity=activity, message=f"Found {found.identifier} {found.title!r}."
    )


@mcp.tool(
    title="Create task",
    description=(
        "Add a new task to a Project. Returns the created task, including its "
        "identifier. Pass status='in_progress' to start it straight away rather "
        "than creating it and updating it afterwards."
    ),
)
async def create_task(
    mcp_ctx: MCPContext,
    title: Annotated[str, Field(min_length=1, description="Short summary of the task.")],
    project: Annotated[
        str | None,
        Field(
            description=(
                "The Project's key, e.g. WEB. Required unless `parent` is given: if the user "
                "hasn't said which Project, call `list_projects` and ask them."
            )
        ),
    ] = None,
    parent: Annotated[
        str | None,
        Field(description="Make it a Subtask of this task (e.g. WEB-42). It goes in the parent's Project."),
    ] = None,
    description: Annotated[str | None, Field(description="Longer detail, if useful.")] = None,
    status: Annotated[
        TaskStatus,
        Field(
            description=(
                "Status to create it in. Defaults to 'todo'; use 'backlog' for someday "
                "work, 'in_progress' for something already underway, or 'done' to log "
                "work that is already done."
            )
        ),
    ] = TaskStatus.todo,
    priority: Annotated[
        TaskPriority,
        Field(description="How urgent this is. Leave as 'none' unless the user says how urgent it is."),
    ] = TaskPriority.none,
    due_date: Annotated[
        dt.date | None, Field(description="When it is due (YYYY-MM-DD).")
    ] = None,
    tags: Annotated[
        list[str] | None, Field(description="Tags such as ['work', 'urgent'].")
    ] = None,
    assignees: AssigneeIds = None,
) -> TaskResult:
    async with _acting(mcp_ctx) as (session, ctx):
        payload = TaskCreate(
            project=project,
            parent=parent,
            title=title,
            description=description,
            status=status,
            priority=priority,
            due_date=due_date,
            tags=tags or [],
            assignees=assignees or [],
        )
        created = await service.create_task(session, ctx, payload)
        task = TaskRead.model_validate(created)

    suffix = "" if task.status is TaskStatus.todo else f" as {task.status.value}"
    return TaskResult(today=ctx.today(), task=task, message=f"Created {task.identifier} {task.title!r}{suffix}.")


@mcp.tool(
    title="Update task",
    description=(
        "Change fields on an existing task. Only the fields you pass are modified; "
        "everything else is left as-is."
    ),
)
async def update_task(
    mcp_ctx: MCPContext,
    task: TaskArg,
    parent: Annotated[
        str | None,
        Field(
            description=(
                "Make it a Subtask of this task (same Project). To make a Subtask a top-level "
                "task again, list 'parent' in `clear`."
            )
        ),
    ] = None,
    project: Annotated[
        str | None,
        Field(
            description=(
                "Move the task to this Project (its key). It gets a new identifier there; "
                "the old one keeps working."
            )
        ),
    ] = None,
    title: Annotated[str | None, Field(description="New title.")] = None,
    description: Annotated[
        str | None,
        Field(
            description=(
                "New description, in Markdown (replaces the existing one). Needs "
                "`description_version`."
            )
        ),
    ] = None,
    description_version: Annotated[
        int | None,
        Field(
            description=(
                "The task's `description_version` from when you last read it. Required "
                "when changing or clearing the description, so you never overwrite "
                "someone else's edit."
            )
        ),
    ] = None,
    status: Annotated[
        TaskStatus | None,
        Field(description="New status: any status can change to any other. 'cancelled' means it won't be done."),
    ] = None,
    priority: Annotated[TaskPriority | None, Field(description="New priority.")] = None,
    due_date: Annotated[dt.date | None, Field(description="New due date (YYYY-MM-DD).")] = None,
    tags: Annotated[
        list[str] | None, Field(description="Replacement tag list (not merged).")
    ] = None,
    assignees: Annotated[
        list[uuid.UUID] | None,
        Field(
            description=(
                "Replacement list of Assignees (not merged), as Member ids from "
                "`list_members`. To add someone, pass the current Assignees plus them."
            )
        ),
    ] = None,
    clear: Annotated[
        list[Clearable] | None,
        Field(
            description=(
                "Fields to empty out, e.g. ['due_date'] to remove a deadline. "
                "Omitting a field leaves it alone, so this is the only way to "
                "erase one. Title, status and priority always have a value and "
                "cannot be cleared — change them instead."
            )
        ),
    ] = None,
) -> TaskResult:
    # An omitted argument and an explicit null look identical by the time they
    # reach here, so "leave it alone" is inferred from absence and erasing a
    # field is a separate, deliberate instruction via `clear`.
    supplied = {
        key: value
        for key, value in {
            "project": project,
            "parent": parent,
            "title": title,
            "description": description,
            "status": status,
            "priority": priority,
            "due_date": due_date,
            "tags": tags,
            "assignees": assignees,
        }.items()
        if value is not None
    }

    cleared = list(dict.fromkeys(clear or []))
    conflicts = sorted(set(cleared) & set(supplied))
    if conflicts:
        raise ToolError(
            f"Contradictory arguments: {', '.join(conflicts)} was given a value and "
            "also listed in `clear`. Do one or the other."
        )

    if not supplied and not cleared:
        raise ToolError(
            "Nothing to change — pass at least one of project, parent, title, description, status, "
            "priority, due_date, tags or assignees alongside task, or use `clear` to "
            "empty a field."
        )

    # Passing these explicitly (rather than omitting them) is what marks them
    # 'set' for pydantic, so service.update_task's exclude_unset lets them through.
    patch: dict[str, object] = dict(supplied)
    for field in cleared:
        patch[field] = [] if field in ("tags", "assignees") else None
    if description_version is not None:
        patch["description_version"] = description_version

    async with _acting(mcp_ctx) as (session, ctx):
        payload = TaskUpdate(**patch)
        changed_task = await service.update_task(session, ctx, task, payload)
        updated = TaskRead.model_validate(changed_task)
        warning = changed_task.warning

    described = sorted(supplied) + [f"cleared {field}" for field in cleared]
    changed = ", ".join(described)
    return TaskResult(
        today=ctx.today(),
        task=updated,
        message=f"Updated {changed} on {updated.identifier} {updated.title!r}.",
        warning=warning,
    )


@mcp.tool(
    title="Task statistics",
    description=(
        "How the work is going, for the whole workspace or one Project: counts by status and "
        "priority, Open and overdue per Assignee, tasks completed in the last seven days, how many "
        "are Blocked, and top tags. Cancelled never counts as completed; archived tasks are left out."
    ),
)
async def task_stats(
    mcp_ctx: MCPContext,
    project: Annotated[str | None, Field(description="Only this Project (its key, e.g. WEB). Omit for the workspace.")] = None,
) -> StatsResult:
    async with _acting(mcp_ctx) as (session, ctx):
        result = await service.stats(session, ctx, project)
    return StatsResult(today=ctx.today(), **result.model_dump())


async def _my_tasks(mcp_ctx: MCPContext | None) -> MyTasksRead:
    async with _acting(mcp_ctx) as (session, ctx):
        return MyTasksRead.model_validate(await service.my_tasks(session, ctx), from_attributes=True)


@mcp.tool(
    title="My tasks",
    description=(
        "My tasks for the Member you act for: every Open, non-archived task and Subtask they're an "
        "Assignee of, from every Project, grouped into overdue, due today, upcoming and no date "
        "(in their timezone)."
    ),
)
async def my_tasks(mcp_ctx: MCPContext) -> MyTasksRead:
    return await _my_tasks(mcp_ctx)


@mcp.tool(
    title="Archive task",
    description=(
        "Archive a task: it leaves normal lists, search and stats, but keeps its "
        "Activity and can be brought back with `unarchive_task`. The way to get rid "
        "of a task; there is no permanent delete."
    ),
)
async def archive_task(mcp_ctx: MCPContext, task: TaskArg) -> TaskResult:
    async with _acting(mcp_ctx) as (session, ctx):
        archived = TaskRead.model_validate(await service.archive_task(session, ctx, task))
    return TaskResult(today=ctx.today(), task=archived, message=f"Archived {archived.identifier} {archived.title!r}.")


@mcp.tool(title="Unarchive task", description="Bring an archived task back into normal lists.")
async def unarchive_task(mcp_ctx: MCPContext, task: TaskArg) -> TaskResult:
    async with _acting(mcp_ctx) as (session, ctx):
        restored = TaskRead.model_validate(await service.unarchive_task(session, ctx, task))
    return TaskResult(today=ctx.today(), task=restored, message=f"Unarchived {restored.identifier} {restored.title!r}.")


@mcp.tool(
    title="Set checklist",
    description=(
        "Change a task's checklist in one call: add, edit, check, uncheck, move or remove "
        "items. Changes apply in order, and all or none: if one fails, nothing changes."
    ),
)
async def set_checklist(
    mcp_ctx: MCPContext,
    task: TaskArg,
    changes: Annotated[
        list[ChecklistChange],
        Field(
            min_length=1,
            description=(
                "e.g. [{'op': 'add', 'text': 'Book the room'}, {'op': 'check', 'id': '<item id>'}, "
                "{'op': 'move', 'id': '<item id>', 'position': 0}]. Item ids come from the task's `checklist`."
            ),
        ),
    ],
) -> TaskResult:
    async with _acting(mcp_ctx) as (session, ctx):
        updated = TaskRead.model_validate(await service.set_checklist(session, ctx, task, changes))
    done = sum(item.checked for item in updated.checklist)
    return TaskResult(
        today=ctx.today(),
        task=updated,
        message=f"{updated.identifier}'s checklist: {done} of {len(updated.checklist)} checked.",
    )


@mcp.tool(
    title="Promote checklist item",
    description=(
        "Turn a checklist item into a Subtask with the same text; the item is removed. "
        "Refused on a Subtask (Subtasks can't have Subtasks) and on a Done task."
    ),
)
async def promote_checklist_item(
    mcp_ctx: MCPContext,
    item_id: Annotated[uuid.UUID, Field(description="The item's id, from the task's `checklist`.")],
) -> TaskResult:
    async with _acting(mcp_ctx) as (session, ctx):
        subtask = TaskRead.model_validate(await service.promote_checklist_item(session, ctx, item_id))
    assert subtask.parent is not None
    return TaskResult(
        today=ctx.today(), task=subtask, message=f"Promoted to {subtask.identifier}, a subtask of {subtask.parent.identifier}."
    )


@mcp.tool(
    title="Add dependency",
    description=(
        "Record that a task is blocked by another, possibly in another Project. A task is "
        "Blocked while any of its blockers is Open. A Dependency that would make a loop is refused."
    ),
)
async def add_dependency(
    mcp_ctx: MCPContext,
    task: TaskArg,
    blocked_by: Annotated[str, Field(description="The blocker's identifier, e.g. OPS-7.")],
) -> TaskResult:
    async with _acting(mcp_ctx) as (session, ctx):
        blocked = TaskRead.model_validate(await service.add_dependency(session, ctx, task, blocked_by=blocked_by))
        blocker = (await service.get_task(session, ctx, blocked_by)).identifier
    return TaskResult(today=ctx.today(), task=blocked, message=f"{blocked.identifier} is blocked by {blocker}.")


@mcp.tool(title="Remove dependency", description="Remove the Dependency saying a task is blocked by another.")
async def remove_dependency(
    mcp_ctx: MCPContext,
    task: TaskArg,
    blocked_by: Annotated[str, Field(description="The blocker's identifier, e.g. OPS-7.")],
) -> TaskResult:
    async with _acting(mcp_ctx) as (session, ctx):
        freed = TaskRead.model_validate(await service.remove_dependency(session, ctx, task, blocked_by=blocked_by))
        blocker = (await service.get_task(session, ctx, blocked_by)).identifier
    return TaskResult(today=ctx.today(), task=freed, message=f"{freed.identifier} is not blocked by {blocker}.")


@mcp.tool(
    title="Add comment",
    description=(
        "Comment on a task, as the user. It appears in the task's activity marked as "
        "written through Claude. Only comment when the user asks you to."
    ),
)
async def add_comment(
    mcp_ctx: MCPContext,
    task: TaskArg,
    body: Annotated[
        str,
        Field(
            min_length=1,
            description="The comment, in Markdown. Mention someone with @[Their name](member id from `list_members`).",
        ),
    ],
) -> CommentResult:
    async with _acting(mcp_ctx) as (session, ctx):
        comment = await service.add_comment(session, ctx, task, CommentCreate(body=body))
        read = CommentRead.model_validate(comment)
        found = await service.get_task(session, ctx, comment.task_id)
    return CommentResult(today=ctx.today(), comment=read, message=f"Commented on {found.identifier}.")


@mcp.tool(
    title="Edit comment",
    description=(
        "Replace the text of one of the user's own comments. It is then shown as "
        "edited. Comments by anyone else can't be edited."
    ),
)
async def edit_comment(
    mcp_ctx: MCPContext,
    comment_id: Annotated[uuid.UUID, Field(description="From the activity `get_task` returns.")],
    body: Annotated[str, Field(min_length=1, description="The new text, in Markdown.")],
) -> CommentResult:
    async with _acting(mcp_ctx) as (session, ctx):
        comment = await service.edit_comment(session, ctx, comment_id, CommentUpdate(body=body))
        read = CommentRead.model_validate(comment)
    return CommentResult(today=ctx.today(), comment=read, message="Comment edited.")


@mcp.tool(
    title="List members",
    description=(
        "The workspace's active Members, with their ids. Use it to turn a name into "
        "an Assignee, or to filter `list_tasks` by Assignee."
    ),
)
async def list_members(mcp_ctx: MCPContext) -> MemberList:
    async with _acting(mcp_ctx) as (session, ctx):
        rows = await service.list_members(session, ctx, active_only=True)
    assert ctx.actor is not None
    members = [
        MemberInfo(id=m.id, display_name=m.display_name, email=m.email, role=m.role, you=m.id == ctx.actor.id)
        for m in rows
    ]
    return MemberList(today=ctx.today(), members=members)


@mcp.tool(
    title="List projects",
    description="Every Project in the workspace, with its key. Task identifiers start with the key.",
)
async def list_projects(mcp_ctx: MCPContext) -> ProjectList:
    async with _acting(mcp_ctx) as (session, ctx):
        rows = await service.list_projects(session, ctx)
    return ProjectList(today=ctx.today(), projects=[ProjectRead.model_validate(row) for row in rows])


@mcp.tool(
    title="Create project",
    description=(
        "Create a Project. Its key (2–5 letters, e.g. OPS) prefixes the identifiers "
        "of the tasks in it and must not already be in use."
    ),
)
async def create_project(
    mcp_ctx: MCPContext,
    name: Annotated[str, Field(min_length=1, description="e.g. 'Q4 launch'.")],
    key: Annotated[str, Field(description="2–5 letters, e.g. QL. Stored in uppercase.")],
    description: Annotated[str | None, Field(description="What the Project is for, in Markdown.")] = None,
) -> ProjectResult:
    async with _acting(mcp_ctx) as (session, ctx):
        payload = ProjectCreate(name=name, key=key, description=description)
        project = ProjectRead.model_validate(await service.create_project(session, ctx, payload))
    return ProjectResult(today=ctx.today(), project=project, message=f"Created {project.name} ({project.key}).")


# ---------------------------------------------------------------------------
# Resources — browsable context, no side effects
# ---------------------------------------------------------------------------
@mcp.resource(
    "tasks://mine",
    name="My tasks",
    description="The connected Member's Open work, grouped by when it's due (the same as `my_tasks`).",
    mime_type="application/json",
)
async def my_tasks_resource() -> str:
    try:
        return (await _my_tasks(None)).model_dump_json(indent=2)
    except ToolError as exc:
        raise ResourceError(str(exc)) from exc


@mcp.resource(
    "tasks://{task}",
    name="Task by identifier",
    description="A single task as JSON, e.g. tasks://WEB-42.",
    mime_type="application/json",
)
async def task_resource(task: str, mcp_ctx: MCPContext) -> str:
    try:
        async with _acting(mcp_ctx) as (session, ctx):
            found = await service.get_task(session, ctx, task)
    except ToolError as exc:
        raise ResourceError(str(exc)) from exc
    return TaskRead.model_validate(found).model_dump_json(indent=2)


# ---------------------------------------------------------------------------
# Prompt — a one-click way to demo the connector
# ---------------------------------------------------------------------------
@mcp.prompt(
    title="Plan my day",
    description="Review the user's own work and propose an order of attack for today.",
)
def plan_my_day(focus: str = "") -> str:
    focus_line = f"\nThe user wants to focus on: {focus}." if focus.strip() else ""
    return (
        "Call `my_tasks`: the user's My tasks, already grouped against their today.\n"
        "Produce a short plan:\n"
        "1. Anything overdue, flagged clearly, oldest first.\n"
        "2. What is due today, in the order given (most pressing first).\n"
        "3. Anything Blocked: say what it waits on rather than scheduling it.\n"
        "4. At most three suggestions from upcoming or undated work to pull forward if there's slack.\n"
        "Keep it under 150 words and do not modify anything without being asked."
        f"{focus_line}"
    )
