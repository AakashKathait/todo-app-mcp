"""Task business logic.

This module is the single source of truth for *what a task operation means*.
The REST router and the MCP tools are both thin wrappers over these functions,
so Claude and the web UI can never drift apart.
"""

from __future__ import annotations

import datetime as dt
import enum
import re
import uuid
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import Select, and_, case, delete, func, not_, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.context import Context, Source
from app.models import (
    CLOSED,
    Activity,
    ActivityKind,
    ChecklistItem,
    Comment,
    IdentifierAlias,
    IdentifierNumber,
    Invitation,
    InvitationStatus,
    Member,
    MemberRole,
    Notification,
    NotificationKind,
    Project,
    Task,
    TaskPriority,
    TaskStatus,
    Workspace,
    dependencies,
    task_assignees,
)
from app.schemas import (
    AssigneeLoad,
    ChecklistChange,
    CommentCreate,
    CommentUpdate,
    Identity,
    InvitationCreate,
    JoinRequest,
    MemberRef,
    ProfileUpdate,
    ProjectCreate,
    ProjectUpdate,
    TaskCreate,
    TaskFilters,
    TaskRef,
    TaskStats,
    TaskUpdate,
)


# ---------------------------------------------------------------------------
# Errors
#
# Every refusal is one of three kinds, so each front door maps them in one
# place: something that doesn't exist, something the Actor may not do, or a
# change that breaks a domain rule. Messages are written for the person (or
# Claude) who has to decide what to do next.
# ---------------------------------------------------------------------------
class NotFound(LookupError):
    """What the request names doesn't exist."""


class NotPermitted(PermissionError):
    """The Actor may not do what they asked."""


class RuleViolated(ValueError):
    """The change would break a domain rule; the message says which."""


class NotInvited(PermissionError):
    """Raised when someone signs in to a Workspace they were not invited to."""

    def __init__(self, email: str) -> None:
        self.email = email
        super().__init__(f"{email} hasn't been invited to this workspace. Ask an admin for an invitation.")


class NotAMember(PermissionError):
    """Raised when a signed-in person has no Member in the Workspace."""


class MemberNotFound(NotFound):
    def __init__(self, member_id: uuid.UUID) -> None:
        super().__init__(f"No member with id {member_id}")


class InvitationNotFound(NotFound):
    def __init__(self, invitation_id: uuid.UUID) -> None:
        super().__init__(f"No invitation with id {invitation_id}")


class CommentNotFound(NotFound):
    def __init__(self, comment_id: uuid.UUID) -> None:
        super().__init__(f"No comment with id {comment_id}")


class ChecklistItemNotFound(NotFound):
    def __init__(self, item_id: uuid.UUID) -> None:
        super().__init__(f"No checklist item with id {item_id} on this task")


class TaskNotFound(NotFound):
    def __init__(self, ref: TaskRef) -> None:
        self.ref = str(ref)
        super().__init__(f"No task matches {self.ref!r}")


class ProjectNotFound(NotFound):
    def __init__(self, ref: str) -> None:
        self.ref = ref
        super().__init__(f"No project matches {ref!r}")


class LastAdmin(RuleViolated):
    """Raised when a change would leave the Workspace without an active Admin."""


class AlreadyAMember(RuleViolated):
    def __init__(self, email: str) -> None:
        self.email = email
        super().__init__(f"{email} is already a member of this workspace.")


class ProjectKeyTaken(RuleViolated):
    def __init__(self, key: str, holder: str) -> None:
        self.key = key
        super().__init__(f"{key} is already the key of {holder}. Choose another key.")


class AssigneeDeactivated(RuleViolated):
    def __init__(self, member: Member) -> None:
        super().__init__(f"{member.display_name} is deactivated and can't be assigned.")


class KeyStillInUse(RuleViolated):
    """A re-key would make an Identifier alias name a different Task from the current identifier."""

    def __init__(self, key: str, number: int) -> None:
        super().__init__(
            f"{key}-{number} still names another task, which had that identifier before, "
            f"so this project can't take the key {key}. Choose another key."
        )


class ProjectArchived(RuleViolated):
    """The Project is Archived, so its Tasks are read-only and nothing new goes in."""

    def __init__(self, project: Project) -> None:
        self.project = project
        super().__init__(
            f"{project.name} is archived, so its tasks are read-only and nothing can be "
            "added to it. An admin can unarchive it."
        )


class StaleDescription(RuleViolated):
    """A Description edit was based on a version someone has since replaced."""

    def __init__(self, task: Task) -> None:
        self.task = task
        super().__init__(
            f"Someone changed the description of {task.identifier} after you read it. "
            "Nothing was saved: read the task again and apply your edit to the current "
            "description."
        )


# ---------------------------------------------------------------------------
# Finding Tasks and Projects
#
# Wherever a Task is expected it can be named by its Task identifier (WEB-42,
# in any case), any of its Identifier aliases, or its id; a Project by its key
# or its id.
# ---------------------------------------------------------------------------
def _tasks() -> Select[tuple[Task]]:
    """Tasks as the database has them now, even ones the session already holds."""
    return select(Task).execution_options(populate_existing=True)


async def _with_family(session: AsyncSession, tasks: list[Task]) -> list[Task]:
    """Attach each Task's parent, Subtasks, blockers and blocked Tasks, read fresh.

    Every Task the service hands out has been through here, so the rules and
    the read models can use `task.parent`, `task.subtasks`, `task.blockers`
    and `task.blocking` freely.
    """
    if not tasks:
        return tasks
    ids = [task.id for task in tasks]
    links = (
        await session.execute(
            select(dependencies.c.blocker_id, dependencies.c.blocked_id).where(
                or_(dependencies.c.blocked_id.in_(ids), dependencies.c.blocker_id.in_(ids))
            )
        )
    ).all()
    parent_ids = {task.parent_id for task in tasks if task.parent_id is not None}
    related_ids = parent_ids | {end for link in links for end in link}
    related = {task.id: task for task in await session.scalars(_tasks().where(Task.id.in_(related_ids)))}
    subtasks = list(await session.scalars(_tasks().where(Task.parent_id.in_(ids)).order_by(Task.number)))

    def in_order(found: list[Task]) -> list[Task]:
        return sorted(found, key=lambda task: (task.project.key, task.number))

    for task in tasks:
        task.parent = related.get(task.parent_id) if task.parent_id is not None else None
        task.subtasks = [sub for sub in subtasks if sub.parent_id == task.id]
        task.blockers = in_order([related[blocker] for blocker, blocked in links if blocked == task.id])
        task.blocking = in_order([related[blocked] for blocker, blocked in links if blocker == task.id])
    return tasks


async def _reload(session: AsyncSession, task: Task) -> Task:
    """The Task as the database now has it (after a commit: trigger-set times, new Subtasks)."""
    reloaded = await session.scalar(_tasks().where(Task.id == task.id))
    assert reloaded is not None
    return (await _with_family(session, [reloaded]))[0]


# Numbers are capped at nine digits: anything longer names no Task, and would
# overflow the database's integer.
_IDENTIFIER = re.compile(r"([A-Za-z]{2,5})-([0-9]{1,9})")


def _as_uuid(ref: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(ref.strip())
    except ValueError:
        return None


def _identifier_clause(ref: str):
    """SQL for "the Task this identifier names, now or as an alias", or None if `ref` isn't shaped like one."""
    match = _IDENTIFIER.fullmatch(ref.strip())
    if match is None:
        return None
    key, number = match[1].upper(), int(match[2])
    current = and_(Task.number == number, Task.project_id.in_(select(Project.id).where(Project.key == key)))
    former = Task.id.in_(
        select(IdentifierAlias.task_id).where(IdentifierAlias.key == key, IdentifierAlias.number == number)
    )
    return or_(current, former)


async def _find_task(session: AsyncSession, ctx: Context, ref: TaskRef, *, lock: bool = False) -> Task:
    """The Task `ref` names, in the Actor's Workspace. With `lock`, its row is locked and re-read, for changing it."""
    actor = _require_actor(ctx)
    if isinstance(ref, uuid.UUID):
        condition = Task.id == ref
    else:
        as_id = _as_uuid(ref)
        condition = Task.id == as_id if as_id is not None else _identifier_clause(ref)

    task = None
    if condition is not None:
        stmt = _tasks().where(condition, Task.project.has(Project.workspace_id == actor.workspace_id))
        if lock:
            stmt = stmt.with_for_update(of=Task)
        task = await session.scalar(stmt)
    if task is None:
        raise TaskNotFound(ref)
    return (await _with_family(session, [task]))[0]


async def _find_project(session: AsyncSession, ctx: Context, ref: str, *, lock: bool = False) -> Project:
    """The Project `ref` names. With `lock`, its row is locked and re-read, for changing it or its counter."""
    actor = _require_actor(ctx)
    as_id = _as_uuid(ref)
    condition = Project.id == as_id if as_id is not None else Project.key == ref.strip().upper()
    stmt = select(Project).where(Project.workspace_id == actor.workspace_id, condition)
    if lock:
        stmt = stmt.with_for_update(key_share=True).execution_options(populate_existing=True)
    project = await session.scalar(stmt)
    if project is None:
        raise ProjectNotFound(ref)
    return project


def _is_archived():
    """SQL for "out of normal views": the Task, or its Project, is Archived."""
    return or_(Task.archived_at.is_not(None), Task.project.has(Project.archived_at.is_not(None)))


def _apply_filters(
    stmt: Select[tuple[Task]], filters: TaskFilters, project: Project | None
) -> Select[tuple[Task]]:
    if filters.archived is True:
        stmt = stmt.where(_is_archived())
    elif filters.archived is False:
        stmt = stmt.where(not_(_is_archived()))

    if project is not None:
        stmt = stmt.where(Task.project_id == project.id)

    if filters.status is not None:
        stmt = stmt.where(Task.status == filters.status)
    elif filters.closed is True:
        stmt = stmt.where(Task.status.in_(CLOSED))
    elif filters.closed is False:
        stmt = stmt.where(Task.status.not_in(CLOSED))

    if filters.priority is not None:
        stmt = stmt.where(Task.priority == filters.priority)

    if filters.blocked is not None:
        stmt = stmt.where(Task.blocked if filters.blocked else not_(Task.blocked))

    if filters.assignee is not None:
        stmt = stmt.where(Task.assignees.any(Member.id == filters.assignee))

    if filters.tag:
        stmt = stmt.where(Task.tags.contains([filters.tag.strip().lower()]))

    if filters.search:
        stmt = stmt.where(_search_predicate(filters.search))

    if filters.due_before is not None:
        stmt = stmt.where(Task.due_date.is_not(None), Task.due_date <= filters.due_before)

    return stmt


# ---------------------------------------------------------------------------
# Search
#
# Matches the Task identifier, the title, the tags, and the description.
# Results are ordered by how good the match is before the usual ordering kicks
# in, so "WEB-42" finds WEB-42 first, and someone typing "demo" gets the task
# *called* "Demo" ahead of one merely tagged #demo, and both ahead of one that
# happens to mention the word in its description.
# ---------------------------------------------------------------------------

# LIKE treats these as wildcards; a user typing "50%" means the characters.
_LIKE_ESCAPE = "\\"


def _escape_like(term: str) -> str:
    for char in ("\\", "%", "_"):
        term = term.replace(char, _LIKE_ESCAPE + char)
    return term


def _tags_as_text():
    """Tags flattened to one string, so a tag can be matched by substring."""
    return func.array_to_string(Task.tags, " ")


def _search_predicate(raw: str):
    term = _escape_like(raw.strip())
    like = f"%{term}%"
    matches = [
        Task.title.ilike(like, escape=_LIKE_ESCAPE),
        _tags_as_text().ilike(like, escape=_LIKE_ESCAPE),
        Task.description.ilike(like, escape=_LIKE_ESCAPE),
    ]
    identifier = _identifier_clause(raw)
    return or_(*matches, identifier) if identifier is not None else or_(*matches)


def _search_rank(raw: str):
    """Lower is better. Identifier beats title beats tags beats description; exact beats prefix beats substring."""
    cleaned = raw.strip()
    term = _escape_like(cleaned)
    like = f"%{term}%"
    prefix = f"{term}%"

    ranks = [
        (func.lower(Task.title) == cleaned.lower(), 1),
        (Task.title.ilike(prefix, escape=_LIKE_ESCAPE), 2),
        (Task.title.ilike(like, escape=_LIKE_ESCAPE), 3),
        (Task.tags.contains([cleaned.lower()]), 4),
        (_tags_as_text().ilike(like, escape=_LIKE_ESCAPE), 5),
    ]
    identifier = _identifier_clause(cleaned)
    if identifier is not None:
        ranks.insert(0, (identifier, 0))
    return case(*ranks, else_=6)


# The computed order both the web app and Claude see: Status (work nearest
# finishing first, Closed last), then most urgent Priority, then soonest due
# date (no date last), then newest.
STATUS_ORDER = [
    TaskStatus.in_review,
    TaskStatus.in_progress,
    TaskStatus.todo,
    TaskStatus.backlog,
    TaskStatus.done,
    TaskStatus.cancelled,
]
PRIORITY_ORDER = [
    TaskPriority.urgent,
    TaskPriority.high,
    TaskPriority.medium,
    TaskPriority.low,
    TaskPriority.none,
]


def _rank(column, order: list) -> object:
    return case({value: rank for rank, value in enumerate(order)}, value=column)


def _ordering(search: str | None = None) -> list:
    base = [
        _rank(Task.status, STATUS_ORDER),
        _rank(Task.priority, PRIORITY_ORDER),
        Task.due_date.asc().nulls_last(),
        Task.created_at.desc(),
    ]
    # Match quality outranks everything else, but only while searching.
    return [_search_rank(search), *base] if search else base


async def _filter_project(session: AsyncSession, ctx: Context, filters: TaskFilters) -> Project | None:
    return await _find_project(session, ctx, filters.project) if filters.project else None


async def list_tasks(session: AsyncSession, ctx: Context, filters: TaskFilters) -> list[Task]:
    stmt = _apply_filters(_tasks(), filters, await _filter_project(session, ctx, filters))
    stmt = stmt.order_by(*_ordering(filters.search)).limit(filters.limit).offset(filters.offset)
    return await _with_family(session, list(await session.scalars(stmt)))


async def count_tasks(session: AsyncSession, ctx: Context, filters: TaskFilters) -> int:
    project = await _filter_project(session, ctx, filters)
    stmt = _apply_filters(select(func.count()).select_from(Task), filters, project)
    return int(await session.scalar(stmt) or 0)


async def get_task(session: AsyncSession, ctx: Context, ref: TaskRef) -> Task:
    return await _find_task(session, ctx, ref)


async def _commit(session: AsyncSession, ctx: Context, *changed: Task | Project) -> None:
    """Commit, then tell open clients which Tasks and Projects changed (ADR 0002).

    Announcing only after the commit means a write that fails announces nothing.
    """
    await session.commit()
    tasks = {item.id for item in changed if isinstance(item, Task)}
    projects = {item.project_id if isinstance(item, Task) else item.id for item in changed}
    await ctx.publisher.announce(tasks, projects)


# ---------------------------------------------------------------------------
# Activity
#
# Every change to a Task is recorded with its Actor and Source. Quick
# successive edits to one field by the same Actor through the same Source are
# merged, so typing a Description doesn't leave forty entries. Some changes
# matter too much to fold into anything else and always stand alone.
# ---------------------------------------------------------------------------
MERGE_WINDOW = dt.timedelta(minutes=5)
NEVER_MERGED = frozenset(
    {"status", "assignees", "archived", "project_archived", "project", "identifier", "parent", "blocked_by", "blocks"}
)
RECENT_ACTIVITY = 20  # what `get_task` shows Claude


def _jsonable(value: object) -> object:
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, dt.date):
        return value.isoformat()
    return value


async def _record(
    session: AsyncSession, ctx: Context, task: Task, kind: ActivityKind, **change: object
) -> Activity:
    actor = _require_actor(ctx)
    now = ctx.now()
    entry = Activity(
        task_id=task.id,
        actor_id=actor.id,
        source=ctx.source,
        kind=kind,
        created_at=now,
        last_merged_at=now,
        **change,
    )
    session.add(entry)
    # Written now, so the next field in the same update sees it as the latest entry.
    await session.flush()
    return entry


async def _record_change(
    session: AsyncSession, ctx: Context, task: Task, field: str, before: object, after: object
) -> Activity:
    """Record a field change, merged into the Task's latest entry when that's a run of the same edit."""
    actor = _require_actor(ctx)
    if field not in NEVER_MERGED:
        # Only the Task's latest entry can absorb this edit, so merging never
        # reorders the feed: anything recorded since, by anyone, ends the run.
        latest = await session.scalar(
            select(Activity).where(Activity.task_id == task.id).order_by(Activity.seq.desc()).limit(1)
        )
        if (
            latest is not None
            and latest.kind is ActivityKind.changed
            and latest.field == field
            and latest.actor_id == actor.id
            and latest.source is ctx.source
            and ctx.now() - latest.last_merged_at <= MERGE_WINDOW
        ):
            latest.after = after
            latest.last_merged_at = ctx.now()
            return latest

    return await _record(session, ctx, task, ActivityKind.changed, field=field, before=before, after=after)


# ---------------------------------------------------------------------------
# Assignees
# ---------------------------------------------------------------------------
async def _assignable(
    session: AsyncSession, ctx: Context, member_ids: list[uuid.UUID], already: Task | None = None
) -> list[Member]:
    """The Members these ids name, each able to be an Assignee.

    A Deactivated Member can't be newly assigned, but one who already is an
    Assignee (Closed Tasks keep them) may stay while the others change. Their
    rows are share-locked, so a Deactivation running at the same moment waits
    for this change and then removes them, rather than missing it.
    """
    actor = _require_actor(ctx)
    wanted = list(dict.fromkeys(member_ids))
    kept = {member.id for member in already.assignees} if already is not None else set()
    found = {
        member.id: member
        for member in await session.scalars(
            select(Member)
            .where(Member.workspace_id == actor.workspace_id, Member.id.in_(wanted))
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
    }
    for member_id in wanted:
        member = found.get(member_id)
        if member is None:
            raise MemberNotFound(member_id)
        if member.deactivated_at is not None and member.id not in kept:
            raise AssigneeDeactivated(member)
    return sorted(found.values(), key=lambda member: member.display_name)


async def _set_assignees(session: AsyncSession, ctx: Context, task: Task, members: list[Member]) -> None:
    """Make `members` the Task's Assignees, recording the change and telling whoever is new."""
    if {m.id for m in members} != {m.id for m in task.assignees}:
        # Recorded by name, as Activity reads: "Ana, Bo" rather than ids.
        before = sorted(m.display_name for m in task.assignees)
        after = sorted(m.display_name for m in members)
        entry = await _record_change(session, ctx, task, "assignees", before, after)
        already = {m.id for m in task.assignees}
        _notify(session, ctx, task, entry, NotificationKind.assigned, [m for m in members if m.id not in already])
    task.assignees = members


# ---------------------------------------------------------------------------
# Notifications
#
# Made in the same transaction as the change that causes them, pointing at its
# Activity entry. Nobody is told about their own change (including one Claude
# made for them), and Deactivated Members are told nothing.
# ---------------------------------------------------------------------------
def _notify(
    session: AsyncSession, ctx: Context, task: Task, entry: Activity, kind: NotificationKind, recipients: list[Member]
) -> None:
    actor = _require_actor(ctx)
    for member in {m.id: m for m in recipients}.values():
        if member.id != actor.id and member.deactivated_at is None:
            session.add(
                Notification(
                    recipient_id=member.id, task_id=task.id, activity_id=entry.id, kind=kind, created_at=ctx.now()
                )
            )


async def task_activity(session: AsyncSession, ctx: Context, ref: TaskRef, limit: int = 50) -> list[Activity]:
    """A Task's Activity, newest first."""
    task = await _find_task(session, ctx, ref)
    rows = await session.scalars(
        select(Activity)
        .where(Activity.task_id == task.id)
        .options(selectinload(Activity.actor), selectinload(Activity.comment))
        .order_by(Activity.seq.desc())
        .limit(limit)
    )
    return list(rows)


async def _take_number(session: AsyncSession, project: Project) -> int:
    """The Project's next Task number, used up for good.

    The update locks the Project's row, so Tasks created at the same moment
    queue here and never share a number.
    """
    taken = (
        await session.execute(
            update(Project)
            .where(Project.id == project.id)
            .values(next_number=Project.next_number + 1)
            .returning(Project.next_number - 1, Project.key)
            .execution_options(synchronize_session=False)
        )
    ).one()
    number, key = taken
    await _record_used(session, project.workspace_id, key, number)
    return number


async def _record_used(session: AsyncSession, workspace_id: uuid.UUID, key: str, number: int) -> None:
    """Remember that KEY-number has named a Task, so it never names another."""
    stmt = insert(IdentifierNumber).values(workspace_id=workspace_id, key=key, last_number=number)
    await session.execute(
        stmt.on_conflict_do_update(
            index_elements=[IdentifierNumber.workspace_id, IdentifierNumber.key],
            set_={"last_number": func.greatest(IdentifierNumber.last_number, stmt.excluded.last_number)},
        )
    )


async def _lock_keys(session: AsyncSession, workspace_id: uuid.UUID, *keys: str) -> None:
    """Hold these Project keys until commit, so creating and re-keying Projects onto the same key queue up."""
    for key in sorted(set(keys)):  # one order everywhere, so two lockers can't deadlock
        await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"project-key:{workspace_id}:{key}"))))


async def _writable(session: AsyncSession, project: Project) -> Project:
    """Refuse changes to Tasks in an Archived Project.

    The Project's row is share-locked until the change commits, so archiving
    it at the same moment waits for the change rather than slipping past it.
    """
    locked = await session.scalar(
        select(Project)
        .where(Project.id == project.id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    assert locked is not None
    return _refuse_archived(locked)


def _refuse_archived(project: Project) -> Project:
    """Refuse new work in an Archived Project. Callers hold the Project's row lock."""
    if project.archived_at is not None:
        raise ProjectArchived(project)
    return project


async def create_task(session: AsyncSession, ctx: Context, payload: TaskCreate) -> Task:
    task, parent = await _new_task(session, ctx, payload)
    await _commit(session, ctx, task, *([parent] if parent is not None else []))
    return await _reload(session, task)


async def _new_task(session: AsyncSession, ctx: Context, payload: TaskCreate) -> tuple[Task, Task | None]:
    """Make a Task (and record it), without committing. Returns it and its parent, if any."""
    _require_actor(ctx)
    # A Subtask goes in its parent's Project; the parent is locked so it can't
    # become Done while open work is added to it.
    parent = await _find_task(session, ctx, payload.parent, lock=True) if payload.parent else None
    if parent is not None:
        _check_parent(None, parent, status=payload.status)
        if payload.project is not None and (await _find_project(session, ctx, payload.project)).id != parent.project_id:
            raise _other_project(parent)
    where = str(parent.project_id) if parent is not None else payload.project
    assert where is not None  # TaskCreate needs a project or a parent
    # Locked for the counter anyway (see _take_number), so an archive can't slip in between.
    project = _refuse_archived(await _find_project(session, ctx, where, lock=True))
    task = Task(
        project=project,
        parent_id=parent.id if parent is not None else None,
        number=await _take_number(session, project),
        title=payload.title,
        description=payload.description,
        status=payload.status,
        priority=payload.priority,
        due_date=payload.due_date,
        tags=payload.tags,
        assignees=await _assignable(session, ctx, payload.assignees),
    )
    _stamp_closing(ctx, task, None, payload.status)

    session.add(task)
    await session.flush()
    created = await _record(session, ctx, task, ActivityKind.created)
    _notify(session, ctx, task, created, NotificationKind.assigned, task.assignees)
    return task, parent


async def update_task(session: AsyncSession, ctx: Context, ref: TaskRef, payload: TaskUpdate) -> Task:
    _require_actor(ctx)
    if payload.status is not None:
        # A Subtask's parent is locked before the Subtask, as everywhere, so a
        # Subtask reopening and its parent becoming Done can't both slip through.
        peek = await _find_task(session, ctx, ref)
        if peek.parent_id is not None:
            await session.execute(select(Task.id).where(Task.id == peek.parent_id).with_for_update(read=True))
    task = await _find_task(session, ctx, ref, lock=True)
    await _writable(session, task.project)
    touched: list[Task] = []  # other Tasks a cascade changed, to announce
    status_changed = payload.status is not None and payload.status is not task.status

    # exclude_unset keeps "not mentioned" distinct from "explicitly set to null",
    # which matters a lot when Claude sends a partial update.
    changes = payload.model_dump(
        exclude_unset=True, exclude={"project", "parent", "status", "description_version", "assignees"}
    )
    status = payload.status if payload.status is not None else task.status
    if "parent" in payload.model_fields_set:
        await _set_parent(session, ctx, task, payload.parent, status)
    if status is not task.status:
        _check_status(task, status)
    if "description" in changes:
        # The row is locked, so two edits based on the same version can't both
        # pass. (The request itself always names a version: see TaskUpdate.)
        if payload.description_version != task.description_version:
            raise StaleDescription(task)
        if changes["description"] != task.description:
            task.description_version += 1
    for field, value in changes.items():
        before, after = _jsonable(getattr(task, field)), _jsonable(value)
        if before != after:
            await _record_change(session, ctx, task, field, before, after)
    if payload.assignees is not None:
        await _set_assignees(session, ctx, task, await _assignable(session, ctx, payload.assignees, already=task))
    if status is not task.status:
        # After the Assignees change, so whoever is assigned now hears of it.
        touched += await _change_status(session, ctx, task, status)
    if payload.project is not None:
        destination = _refuse_archived(await _find_project(session, ctx, payload.project, lock=True))
        touched += await _move_with_subtasks(session, ctx, task, destination)
    for field, value in changes.items():
        setattr(task, field, value)

    await _commit(session, ctx, task, *touched)
    updated = await _reload(session, task)
    # The change stands either way; this is only what the person should know about it.
    updated.warning = _blocked_warning(updated) if status_changed else None
    return updated


# ---------------------------------------------------------------------------
# Subtasks
#
# One level deep, always in the parent's Project. A parent can't be Done while
# a Subtask is Open; cancelling, moving or archiving a parent does the same to
# its Subtasks, each change in that Subtask's own Activity.
# ---------------------------------------------------------------------------
class OpenSubtasks(RuleViolated):
    """A parent can't become Done while any of its Subtasks is Open."""

    def __init__(self, task: Task, open_subtasks: list[Task]) -> None:
        self.identifiers = [sub.identifier for sub in open_subtasks]
        super().__init__(
            f"{task.identifier} can't be Done while these subtasks are open: {', '.join(self.identifiers)}. "
            "Finish or cancel them first."
        )


def _other_project(parent: Task) -> RuleViolated:
    return RuleViolated(
        f"A subtask is always in the same project as its parent, and {parent.identifier} is in "
        f"{parent.project.name} ({parent.project.key})."
    )


def _done_parent(parent: Task) -> RuleViolated:
    return RuleViolated(f"{parent.identifier} is Done, so it can't have open subtasks: reopen {parent.identifier} first.")


def _check_parent(task: Task | None, parent: Task, *, status: TaskStatus) -> None:
    """Refuse making `task` (or, when None, a new Task with `status`) a Subtask of `parent`."""
    if task is not None and task.id == parent.id:
        raise RuleViolated("A task can't be its own parent.")
    if parent.parent_id is not None:
        raise RuleViolated(f"{parent.identifier} is itself a subtask, and subtasks can't have subtasks.")
    if parent.archived_at is not None:
        raise RuleViolated(f"{parent.identifier} is archived: unarchive it before giving it subtasks.")
    if task is not None and task.subtasks:
        raise RuleViolated(f"{task.identifier} has subtasks, so it can't become a subtask itself.")
    if task is not None and task.project_id != parent.project_id:
        raise _other_project(parent)
    if parent.status is TaskStatus.done and status not in CLOSED:
        raise _done_parent(parent)


def _check_status(task: Task, status: TaskStatus) -> None:
    """Refuse a Status change that would leave a Done parent with open work under it."""
    if status is TaskStatus.done:
        # Archived Subtasks too: archiving hides a Subtask, it doesn't finish it.
        still_open = [sub for sub in task.subtasks if sub.status not in CLOSED]
        if still_open:
            raise OpenSubtasks(task, still_open)
    parent = task.parent
    if parent is not None and parent.status is TaskStatus.done and status not in CLOSED and task.status in CLOSED:
        raise _done_parent(parent)


async def _locked_subtasks(session: AsyncSession, task: Task) -> list[Task]:
    """The Task's Subtasks, locked and re-read, for a cascade to change."""
    rows = await session.scalars(
        select(Task)
        .where(Task.parent_id == task.id)
        .order_by(Task.number)
        .with_for_update(of=Task)
        .execution_options(populate_existing=True)
    )
    return list(rows)


async def _set_parent(
    session: AsyncSession, ctx: Context, task: Task, parent_ref: str | None, status: TaskStatus
) -> None:
    parent = await _find_task(session, ctx, parent_ref, lock=True) if parent_ref is not None else None
    if parent is not None:
        _check_parent(task, parent, status=status)
    if (parent.id if parent is not None else None) != task.parent_id:
        before = task.parent.identifier if task.parent is not None else None
        await _record_change(session, ctx, task, "parent", before, parent.identifier if parent is not None else None)
        task.parent_id = parent.id if parent is not None else None
        task.parent = parent


async def _change_status(session: AsyncSession, ctx: Context, task: Task, status: TaskStatus) -> list[Task]:
    """Record, notify, time and make a Status change. Cancelling a parent cancels its Open Subtasks.

    Returns the other Tasks it changed.
    """
    entry = await _record_change(session, ctx, task, "status", task.status.value, status.value)
    _notify(session, ctx, task, entry, NotificationKind.status_changed, task.assignees)
    if task.status not in CLOSED and status in CLOSED and not task.archived:
        await _tell_blocked(session, ctx, task, entry)
    _stamp_closing(ctx, task, task.status, status)
    task.status = status

    cascaded: list[Task] = []
    if status is TaskStatus.cancelled:
        for sub in await _locked_subtasks(session, task):
            if sub.status not in CLOSED:
                await _change_status(session, ctx, sub, TaskStatus.cancelled)
                cascaded.append(sub)
    return cascaded


async def _move_with_subtasks(session: AsyncSession, ctx: Context, task: Task, destination: Project) -> list[Task]:
    """Move a Task, and its Subtasks with it. A Subtask can't move on its own. Returns the Subtasks moved."""
    if destination.id == task.project_id:
        return []
    if task.parent is not None:
        raise RuleViolated(
            f"{task.identifier} is a subtask of {task.parent.identifier}, and subtasks stay with their parent: "
            f"move {task.parent.identifier} instead."
        )
    await _move(session, ctx, task, destination)
    subtasks = await _locked_subtasks(session, task)
    for sub in subtasks:
        await _move(session, ctx, sub, destination)
    return subtasks


async def _move(session: AsyncSession, ctx: Context, task: Task, destination: Project) -> None:
    """Give the Task the next number in `destination`. Its current identifier becomes an Identifier alias."""
    before = task.identifier
    session.add(IdentifierAlias(key=task.project.key, number=task.number, task_id=task.id))
    task.number = await _take_number(session, destination)
    task.project = destination
    await _record_change(session, ctx, task, "project", before, task.identifier)


def _stamp_closing(ctx: Context, task: Task, before: TaskStatus | None, after: TaskStatus) -> None:
    """Entering Done or Cancelled is timed by the context's clock.

    The database trigger clears these times on leaving and keeps a time it is
    given on entering, so "when" comes from the context rather than the
    database's clock.
    """
    if after is TaskStatus.done and before is not TaskStatus.done:
        task.completed_at = ctx.now()
    if after is TaskStatus.cancelled and before is not TaskStatus.cancelled:
        task.cancelled_at = ctx.now()


# ---------------------------------------------------------------------------
# Dependencies
#
# A Task is Blocked while any blocker is Open and not Archived; that is worked
# out on every read (models.Task.blocked), never stored. Dependencies may cross
# Projects; a Task can't block itself, and no chain of Dependencies may loop back.
# ---------------------------------------------------------------------------
class DependencyCycle(RuleViolated):
    def __init__(self, chain: list[str]) -> None:
        self.chain = chain
        super().__init__(
            f"That would make a loop where each task blocks the next: {' → '.join(chain)}. "
            "Remove one of those Dependencies first."
        )


async def _downstream_path(session: AsyncSession, start: uuid.UUID, target: uuid.UUID) -> list[uuid.UUID] | None:
    """The chain of Tasks `start` blocks, directly or not, that ends at `target`; None if there is none."""
    row = await session.execute(
        text(
            """
            with recursive downstream(id, path) as (
                select blocked_id, array[blocker_id, blocked_id]
                from public.dependencies where blocker_id = :start
                union all
                select d.blocked_id, downstream.path || d.blocked_id
                from public.dependencies d join downstream on d.blocker_id = downstream.id
                where not d.blocked_id = any(downstream.path)
            )
            select path from downstream where id = :target limit 1
            """
        ),
        {"start": start, "target": target},
    )
    found = row.scalar_one_or_none()
    return list(found) if found is not None else None


async def _identifiers_of(session: AsyncSession, task_ids: list[uuid.UUID]) -> list[str]:
    rows = await session.scalars(select(Task).where(Task.id.in_(task_ids)))
    by_id = {task.id: task.identifier for task in rows}
    return [by_id[task_id] for task_id in task_ids]


async def _dependency_ends(session: AsyncSession, ctx: Context, blocked_ref: TaskRef, blocker_ref: TaskRef) -> tuple[Task, Task]:
    """Both Tasks of a Dependency, locked, each in a Project that isn't Archived.

    One lock for all Dependency changes in the Workspace, so two Dependencies
    added at the same moment can't close a loop between them.
    """
    actor = _require_actor(ctx)
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"dependencies:{actor.workspace_id}"))))
    blocked = await _find_task(session, ctx, blocked_ref, lock=True)
    blocker = await _find_task(session, ctx, blocker_ref, lock=True)
    await _writable(session, blocked.project)
    await _writable(session, blocker.project)
    return blocked, blocker


async def _record_dependency_change(session: AsyncSession, ctx: Context, blocked: Task, blocker: Task) -> None:
    """One entry on each end of a Dependency just added or removed: the blocked Task's blockers, and the blocker's blocked Tasks."""
    before_blockers = sorted(t.identifier for t in blocked.blockers)
    before_blocking = sorted(t.identifier for t in blocker.blocking)
    after_blockers = sorted({*before_blockers} ^ {blocker.identifier})
    after_blocking = sorted({*before_blocking} ^ {blocked.identifier})
    await _record_change(session, ctx, blocked, "blocked_by", before_blockers, after_blockers)
    await _record_change(session, ctx, blocker, "blocks", before_blocking, after_blocking)


async def add_dependency(session: AsyncSession, ctx: Context, ref: TaskRef, *, blocked_by: TaskRef) -> Task:
    """Record that the Task `ref` is blocked by `blocked_by`. Returns the blocked Task."""
    blocked, blocker = await _dependency_ends(session, ctx, ref, blocked_by)
    if blocked.id == blocker.id:
        raise RuleViolated(f"{blocked.identifier} can't block itself.")
    if any(existing.id == blocker.id for existing in blocked.blockers):
        return blocked
    loop = await _downstream_path(session, blocked.id, blocker.id)
    if loop is not None:
        raise DependencyCycle([blocker.identifier, *await _identifiers_of(session, loop)])

    await session.execute(insert(dependencies).values(blocker_id=blocker.id, blocked_id=blocked.id))
    await _record_dependency_change(session, ctx, blocked, blocker)
    await _commit(session, ctx, blocked, blocker)
    return await _reload(session, blocked)


async def remove_dependency(session: AsyncSession, ctx: Context, ref: TaskRef, *, blocked_by: TaskRef) -> Task:
    """Remove the Dependency of the Task `ref` on its blocker `blocked_by`. Returns the Task."""
    blocked, blocker = await _dependency_ends(session, ctx, ref, blocked_by)
    if not any(existing.id == blocker.id for existing in blocked.blockers):
        return blocked
    await session.execute(
        delete(dependencies).where(
            dependencies.c.blocker_id == blocker.id, dependencies.c.blocked_id == blocked.id
        )
    )
    await _record_dependency_change(session, ctx, blocked, blocker)
    await _commit(session, ctx, blocked, blocker)
    return await _reload(session, blocked)


async def _tell_blocked(session: AsyncSession, ctx: Context, blocker: Task, entry: Activity) -> None:
    """`blocker` has just been cleared out of the way (it's Closed or Archived now): tell the Assignees of each Open Task it blocked."""
    blocked = await session.scalars(
        select(Task)
        .join(dependencies, dependencies.c.blocked_id == Task.id)
        .where(dependencies.c.blocker_id == blocker.id, Task.status.not_in(CLOSED), not_(_is_archived()))
    )
    for task in blocked:
        _notify(session, ctx, task, entry, NotificationKind.blocker_cleared, task.assignees)


def _blocked_warning(task: Task) -> str | None:
    """What to tell someone who just changed the Status of a Blocked Task. The change itself stands."""
    if not task.blocked:
        return None
    holding_up = [blocker.identifier for blocker in task.blockers if blocker.blocks_now]
    which = "which is" if len(holding_up) == 1 else "which are"
    return f"{task.identifier} is Blocked by {', '.join(holding_up)}, {which} still open."


# ---------------------------------------------------------------------------
# Checklists
#
# Changes arrive as a list and apply all or none: each is checked against the
# Checklist as the earlier ones left it, and nothing is written unless every
# one works. Positions are kept as 0..n-1.
# ---------------------------------------------------------------------------
def _checklist_lines(items: list[ChecklistItem]) -> list[str]:
    """How Activity shows a Checklist: one line per item, ticked or not."""
    return [f"[{'x' if item.checked else ' '}] {item.text}" for item in items]


async def set_checklist(session: AsyncSession, ctx: Context, ref: TaskRef, changes: list[ChecklistChange]) -> Task:
    _require_actor(ctx)
    task = await _find_task(session, ctx, ref, lock=True)
    await _writable(session, task.project)
    before = _checklist_lines(task.checklist)

    items = list(task.checklist)
    _check_checklist_changes(items, changes)  # before touching anything: all or none
    _apply_checklist_changes(task, items, changes)

    for position, item in enumerate(items):
        item.position = position
    task.checklist = items
    after = _checklist_lines(items)
    if after != before:
        await _record_change(session, ctx, task, "checklist", before, after)
    await _commit(session, ctx, task)
    return await _reload(session, task)


def _check_checklist_changes(items: list[ChecklistItem], changes: list[ChecklistChange]) -> None:
    """Refuse the whole list if any change names an item that isn't there by then."""
    present = {item.id for item in items}
    for change in changes:
        if change.op == "add":
            continue
        if change.id not in present:
            raise ChecklistItemNotFound(change.id)
        if change.op == "remove":
            present.discard(change.id)


def _apply_checklist_changes(task: Task, items: list[ChecklistItem], changes: list[ChecklistChange]) -> None:
    """Apply `changes` (already checked) to `items` in order, in memory."""
    by_id = {item.id: item for item in items}

    def find(item_id: uuid.UUID | None) -> ChecklistItem:
        assert item_id is not None
        return by_id[item_id]

    for change in changes:
        if change.op == "add":
            item = ChecklistItem(task_id=task.id, text=change.text, checked=False, position=0)
            at = len(items) if change.position is None else min(change.position, len(items))
            items.insert(at, item)
        elif change.op == "edit":
            find(change.id).text = change.text
        elif change.op in ("check", "uncheck"):
            find(change.id).checked = change.op == "check"
        elif change.op == "move":
            item = find(change.id)
            items.remove(item)
            items.insert(min(change.position, len(items)), item)
        elif change.op == "remove":
            items.remove(find(change.id))
            by_id.pop(change.id)


async def promote_checklist_item(session: AsyncSession, ctx: Context, item_id: uuid.UUID) -> Task:
    """Turn a Checklist item into a Subtask with the same text. Returns the new Subtask."""
    _require_actor(ctx)
    item = await session.get(ChecklistItem, item_id)
    if item is None:
        raise ChecklistItemNotFound(item_id)
    task = await _find_task(session, ctx, item.task_id, lock=True)
    await _writable(session, task.project)
    # Before anything changes: a Subtask, a Done Task or an archived one can't gain a Subtask.
    _check_parent(None, task, status=TaskStatus.todo)

    before = _checklist_lines(task.checklist)
    remaining = [other for other in task.checklist if other.id != item.id]
    for position, other in enumerate(remaining):
        other.position = position
    task.checklist = remaining
    await _record_change(session, ctx, task, "checklist", before, _checklist_lines(remaining))
    # Written now: making the Subtask re-reads its parent, and must see the item gone.
    await session.flush()
    subtask, _ = await _new_task(session, ctx, TaskCreate(parent=str(task.id), title=item.text))
    await _commit(session, ctx, task, subtask)
    return await _reload(session, subtask)


async def _set_archived(session: AsyncSession, ctx: Context, ref: TaskRef, archived: bool) -> Task:
    """Archive or unarchive a Task, and its Subtasks with it."""
    _require_actor(ctx)
    task = await _find_task(session, ctx, ref, lock=True)
    await _writable(session, task.project)
    if (task.archived_at is not None) == archived:
        return task
    if not archived and task.parent is not None and task.parent.archived_at is not None:
        raise RuleViolated(
            f"{task.identifier} is a subtask of {task.parent.identifier}, which is archived: "
            f"unarchive {task.parent.identifier} first."
        )
    archived_with_it = task.archived_at  # Subtasks archived in the same moment came with it
    await _record_archived(session, ctx, task, archived)
    if archived:
        subtasks = [sub for sub in await _locked_subtasks(session, task) if sub.archived_at is None]
    else:
        subtasks = [sub for sub in await _locked_subtasks(session, task) if sub.archived_at == archived_with_it]
    for sub in subtasks:
        await _record_archived(session, ctx, sub, archived)
    await _commit(session, ctx, task, *subtasks)
    return await _reload(session, task)


async def _record_archived(session: AsyncSession, ctx: Context, task: Task, archived: bool) -> None:
    entry = await _record_change(session, ctx, task, "archived", not archived, archived)
    if archived and task.status not in CLOSED:
        await _tell_blocked(session, ctx, task, entry)
    task.archived_at = ctx.now() if archived else None


async def archive_task(session: AsyncSession, ctx: Context, ref: TaskRef) -> Task:
    """Any Member can archive a Task: it leaves normal views, search and stats, with its Activity kept."""
    return await _set_archived(session, ctx, ref, True)


async def unarchive_task(session: AsyncSession, ctx: Context, ref: TaskRef) -> Task:
    return await _set_archived(session, ctx, ref, False)


async def delete_task(session: AsyncSession, ctx: Context, ref: TaskRef) -> Task:
    """Admins only, and web only: gone for good, with everything attached. Its number stays used."""
    _require_admin(ctx, "Only an admin can delete a task permanently. Archive it instead.")
    _require_web(ctx, "Tasks can be deleted permanently")
    task = await _find_task(session, ctx, ref)
    await session.delete(task)
    await _commit(session, ctx, task)
    return task


async def stats(session: AsyncSession, ctx: Context, project: str | None = None) -> TaskStats:
    """How the work is going, in the Workspace or one Project, as the viewer's calendar sees it."""
    today = ctx.today()
    scoped = await _find_project(session, ctx, project) if project else None
    # Archived Tasks, and those in Archived Projects, don't count.
    live = and_(not_(_is_archived()), *([Task.project_id == scoped.id] if scoped else []))
    is_open = and_(live, Task.status.not_in(CLOSED))

    async def count(*where) -> int:
        return int(await session.scalar(select(func.count()).select_from(Task).where(*where)) or 0)

    status_rows = await session.execute(select(Task.status, func.count()).where(live).group_by(Task.status))
    by_status = dict(status_rows.all())

    priority_rows = await session.execute(select(Task.priority, func.count()).where(live).group_by(Task.priority))
    by_priority = dict(priority_rows.all())

    # The last seven days, today included, start at midnight six days ago where the viewer is.
    since = dt.datetime.combine(today - dt.timedelta(days=6), dt.time.min, tzinfo=ctx.timezone)

    load_rows = await session.execute(
        select(Member, func.count(), func.count().filter(Task.due_date < today))
        .join(task_assignees, task_assignees.c.member_id == Member.id)
        .join(Task, Task.id == task_assignees.c.task_id)
        .where(is_open)
        .group_by(Member.id)
        .order_by(Member.display_name)
    )

    tag_rows = await session.execute(select(Task.tags).where(live, func.cardinality(Task.tags) > 0))
    tag_counter: Counter[str] = Counter()
    for (tags,) in tag_rows:
        tag_counter.update(tags)

    return TaskStats(
        project_key=scoped.key if scoped else None,
        total=sum(by_status.values()),
        open=sum(n for status, n in by_status.items() if status not in CLOSED),
        by_status={status.value: by_status.get(status, 0) for status in TaskStatus},
        by_priority={priority.value: by_priority.get(priority, 0) for priority in PRIORITY_ORDER},
        overdue=await count(is_open, Task.due_date < today),
        due_today=await count(is_open, Task.due_date == today),
        blocked=await count(is_open, Task.blocked),
        completed_last_7_days=await count(live, Task.status == TaskStatus.done, Task.completed_at >= since),
        by_assignee=[
            AssigneeLoad(member=MemberRef.model_validate(member), open=open_, overdue=overdue)
            for member, open_, overdue in load_rows
        ],
        top_tags=dict(tag_counter.most_common(10)),
    )


# ---------------------------------------------------------------------------
# My tasks
#
# A Member's Open, non-Archived Tasks and Subtasks from every Project, on which
# they're an Assignee: grouped Overdue / Today / Upcoming / No date against
# today in their timezone. Tasks they created but aren't an Assignee of don't
# count.
# ---------------------------------------------------------------------------
@dataclass
class MyTasks:
    today: dt.date
    overdue: list[Task]
    due_today: list[Task]
    upcoming: list[Task]
    no_date: list[Task]


async def my_tasks(session: AsyncSession, ctx: Context) -> MyTasks:
    """The Actor's My tasks."""
    actor = _require_actor(ctx)
    today = ctx.today()
    rows = await session.scalars(
        _tasks()
        .where(Task.assignees.any(Member.id == actor.id), Task.status.not_in(CLOSED), not_(_is_archived()))
        .order_by(*_ordering())
    )
    tasks = await _with_family(session, list(rows))

    def due(task: Task) -> dt.date:
        assert task.due_date is not None
        return task.due_date

    # Dated groups by date first; otherwise (and within a date) the computed order stands.
    return MyTasks(
        today=today,
        overdue=sorted((t for t in tasks if t.due_date is not None and t.due_date < today), key=due),
        due_today=[t for t in tasks if t.due_date == today],
        upcoming=sorted((t for t in tasks if t.due_date is not None and t.due_date > today), key=due),
        no_date=[t for t in tasks if t.due_date is None],
    )


# ---------------------------------------------------------------------------
# Reading Notifications (they're made where their causes are: see _notify)
# ---------------------------------------------------------------------------
async def list_notifications(
    session: AsyncSession, ctx: Context, *, unread_only: bool = False, limit: int = 50
) -> list[Notification]:
    """The Actor's own Notifications, newest first, with their Task and Activity entry."""
    actor = _require_actor(ctx)
    stmt = (
        select(Notification)
        .join(Notification.activity)
        .where(Notification.recipient_id == actor.id)
        .options(
            selectinload(Notification.task),
            selectinload(Notification.activity).selectinload(Activity.actor),
            selectinload(Notification.activity).selectinload(Activity.comment),
        )
        # Times can tie; the Activity's recording order can't.
        .order_by(Notification.created_at.desc(), Activity.seq.desc())
        .limit(limit)
    )
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    return list(await session.scalars(stmt))


async def unread_notification_count(session: AsyncSession, ctx: Context) -> int:
    actor = _require_actor(ctx)
    count = await session.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.recipient_id == actor.id, Notification.read_at.is_(None))
    )
    return int(count or 0)


async def mark_notifications_read(
    session: AsyncSession, ctx: Context, notification_ids: list[uuid.UUID] | None = None
) -> int:
    """Mark the Actor's own Notifications read: these ones, or (with no ids) all of them. Returns how many."""
    actor = _require_actor(ctx)
    stmt = (
        update(Notification)
        .where(Notification.recipient_id == actor.id, Notification.read_at.is_(None))
        .values(read_at=ctx.now())
        .execution_options(synchronize_session=False)
    )
    if notification_ids is not None:
        stmt = stmt.where(Notification.id.in_(notification_ids))
    result = await session.execute(stmt)
    await session.commit()
    return result.rowcount


# ---------------------------------------------------------------------------
# Comments
#
# Anyone can comment on a Task. Only the author can edit or delete their own
# Comment, Admins included. Deleting erases the text but keeps the entry.
# ---------------------------------------------------------------------------
async def add_comment(session: AsyncSession, ctx: Context, ref: TaskRef, payload: CommentCreate) -> Comment:
    actor = _require_actor(ctx)
    task = await _find_task(session, ctx, ref)
    await _writable(session, task.project)
    comment = Comment(task_id=task.id, author_id=actor.id, source=ctx.source, body=payload.body, created_at=ctx.now())
    session.add(comment)
    await session.flush()
    entry = await _record(session, ctx, task, ActivityKind.commented, comment_id=comment.id)
    mentioned = await _mentioned(session, ctx, payload.body)
    _notify(session, ctx, task, entry, NotificationKind.mentioned, mentioned)
    # One Notification each: a Mentioned Assignee hears of the Mention, not also of the Comment.
    told = {member.id for member in mentioned}
    _notify(session, ctx, task, entry, NotificationKind.commented, [m for m in task.assignees if m.id not in told])
    await _commit(session, ctx, task)
    return comment


async def _own_comment(session: AsyncSession, ctx: Context, comment_id: uuid.UUID) -> tuple[Comment, Task]:
    """The Actor's own Comment, locked for changing, and its Task."""
    actor = _require_actor(ctx)
    comment = await session.get(Comment, comment_id, with_for_update=True)
    if comment is None:
        raise CommentNotFound(comment_id)
    if comment.author_id != actor.id:
        raise NotPermitted("Only a comment's author can edit or delete it.")
    task = await _find_task(session, ctx, comment.task_id)
    await _writable(session, task.project)
    return comment, task


async def edit_comment(session: AsyncSession, ctx: Context, comment_id: uuid.UUID, payload: CommentUpdate) -> Comment:
    comment, task = await _own_comment(session, ctx, comment_id)
    if comment.deleted_at is not None:
        raise RuleViolated("That comment was deleted, so it can't be edited.")
    if payload.body != comment.body:
        already = {member.id for member in await _mentioned(session, ctx, comment.body)}
        comment.body = payload.body
        comment.edited_at = ctx.now()
        newly = [member for member in await _mentioned(session, ctx, payload.body) if member.id not in already]
        if newly:
            entry = await session.scalar(select(Activity).where(Activity.comment_id == comment.id))
            assert entry is not None
            _notify(session, ctx, task, entry, NotificationKind.mentioned, newly)
    await _commit(session, ctx, task)
    return comment


# A Mention as Comments carry it: @[Display name](member id). The web app's
# picker writes it, and Claude writes it from `list_members`.
_MENTION = re.compile(r"@\[[^\]\n]{1,100}\]\(([0-9a-fA-F-]{36})\)")


async def _mentioned(session: AsyncSession, ctx: Context, body: str | None) -> list[Member]:
    """The active Members a Comment Mentions. Unknown or Deactivated ones are just text."""
    ids = set()
    for found in _MENTION.findall(body or ""):
        try:
            ids.add(uuid.UUID(found))
        except ValueError:
            continue
    if not ids:
        return []
    actor = _require_actor(ctx)
    rows = await session.scalars(
        select(Member).where(
            Member.workspace_id == actor.workspace_id, Member.id.in_(ids), Member.deactivated_at.is_(None)
        )
    )
    return list(rows)


async def delete_comment(session: AsyncSession, ctx: Context, comment_id: uuid.UUID) -> Comment:
    comment, task = await _own_comment(session, ctx, comment_id)
    if comment.deleted_at is None:
        comment.body = None
        comment.deleted_at = ctx.now()
    await _commit(session, ctx, task)
    return comment


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------
async def list_projects(session: AsyncSession, ctx: Context, *, archived: bool | None = False) -> list[Project]:
    """Every Project in the Workspace: every Member sees them all.

    Archived Projects are left out unless asked for (`archived=True` for only
    those, `None` for everything).
    """
    actor = _require_actor(ctx)
    stmt = select(Project).where(Project.workspace_id == actor.workspace_id).order_by(func.lower(Project.name))
    if archived is not None:
        stmt = stmt.where(Project.archived_at.is_not(None) if archived else Project.archived_at.is_(None))
    return list(await session.scalars(stmt))


async def _key_holder(session: AsyncSession, workspace_id: uuid.UUID, key: str) -> Project | None:
    return await session.scalar(select(Project).where(Project.workspace_id == workspace_id, Project.key == key))


async def create_project(session: AsyncSession, ctx: Context, payload: ProjectCreate) -> Project:
    """Any Member can create a Project. Its key must be free in the Workspace."""
    actor = _require_actor(ctx)
    await _lock_keys(session, actor.workspace_id, payload.key)
    holder = await _key_holder(session, actor.workspace_id, payload.key)
    if holder is not None:
        raise ProjectKeyTaken(payload.key, holder.name)

    project = Project(
        workspace_id=actor.workspace_id,
        name=payload.name,
        key=payload.key,
        description=payload.description,
        next_number=await _first_free_number(session, actor.workspace_id, payload.key),
    )
    session.add(project)
    await _commit_key_change(session, ctx, project)
    await session.refresh(project)
    return project


async def _commit_key_change(session: AsyncSession, ctx: Context, project: Project, *renumbered: Task) -> None:
    """Commit a Project whose key is new. The key lock makes a clash unlikely; the unique index makes it impossible."""
    key = project.key
    try:
        await _commit(session, ctx, project, *renumbered)
    except IntegrityError:
        await session.rollback()
        holder = await _key_holder(session, project.workspace_id, key)
        raise ProjectKeyTaken(key, holder.name if holder else "another project") from None


async def _first_free_number(session: AsyncSession, workspace_id: uuid.UUID, key: str) -> int:
    """The first number under `key` that has never named a Task, even one since moved, re-keyed or deleted."""
    used = await session.scalar(
        select(IdentifierNumber.last_number).where(
            IdentifierNumber.workspace_id == workspace_id, IdentifierNumber.key == key
        )
    )
    return (used or 0) + 1


async def update_project(session: AsyncSession, ctx: Context, ref: str, payload: ProjectUpdate) -> Project:
    """Admins only, and web only: rename a Project, or change its key."""
    _require_admin(ctx, "Only an admin can rename a project or change its key.")
    _require_web(ctx, "Projects can be renamed and re-keyed")
    # Locked, so no Task is created in or moved into it while its key changes.
    project = await _find_project(session, ctx, ref, lock=True)
    changes = payload.model_dump(exclude_unset=True, exclude={"key"})
    rekeyed: list[Task] = []
    if payload.key is not None and payload.key != project.key:
        rekeyed = await _rekey(session, ctx, project, payload.key)
    for field, value in changes.items():
        setattr(project, field, value)
    if rekeyed or payload.key is not None:
        await _commit_key_change(session, ctx, project, *rekeyed)
    else:
        await _commit(session, ctx, project)
    await session.refresh(project)
    return project


async def _rekey(session: AsyncSession, ctx: Context, project: Project, key: str) -> list[Task]:
    """Give the Project a new key. Every Task in it keeps its number, and gets an Identifier alias for the old key.

    The new key may have been used before, and its Identifier aliases still
    resolve. Any that belong to this Project's own Tasks (re-keying back) become
    current again; any that would name a different Task than this Project's
    same-numbered one make the key unusable here. The caller holds the Project's
    row lock.
    """
    old_key = project.key
    await _lock_keys(session, project.workspace_id, old_key, key)
    holder = await _key_holder(session, project.workspace_id, key)
    if holder is not None:
        raise ProjectKeyTaken(key, holder.name)

    tasks = list(await session.scalars(select(Task).where(Task.project_id == project.id).with_for_update(of=Task)))
    by_number = {task.number: task for task in tasks}
    aliases_under_key = list(await session.scalars(select(IdentifierAlias).where(IdentifierAlias.key == key)))
    for alias in aliases_under_key:
        owner = by_number.get(alias.number)
        if owner is not None and owner.id != alias.task_id:
            raise KeyStillInUse(key, alias.number)

    for alias in aliases_under_key:
        if alias.number in by_number:
            await session.delete(alias)  # the Task's own Identifier alias, current again
    for task in tasks:
        session.add(IdentifierAlias(key=old_key, number=task.number, task_id=task.id))
        await _record_change(session, ctx, task, "identifier", f"{old_key}-{task.number}", f"{key}-{task.number}")
    project.key = key
    # Carry on after anything ever numbered under the new key; record what this Project has used under it.
    project.next_number = max(project.next_number, await _first_free_number(session, project.workspace_id, key))
    if project.next_number > 1:
        await _record_used(session, project.workspace_id, key, project.next_number - 1)
    return tasks


async def _set_project_archived(session: AsyncSession, ctx: Context, ref: str, archived: bool) -> Project:
    _require_admin(ctx, "Only an admin can archive or unarchive a project.")
    _require_web(ctx, "Projects can be archived and unarchived")
    # Locked, so a change to one of its Tasks either finishes first or sees the archive.
    project = await _find_project(session, ctx, ref, lock=True)
    if (project.archived_at is not None) == archived:
        return project
    project.archived_at = ctx.now() if archived else None
    # Written first: reading the Tasks re-reads their Project, which must be archived by then.
    await session.flush()
    tasks = list(await session.scalars(_tasks().where(Task.project_id == project.id).with_for_update(of=Task)))
    for task in tasks:
        # Recorded on each Task, whose Activity is where people look; an Open one
        # that blocked anything elsewhere has just been cleared out of the way.
        entry = await _record_change(session, ctx, task, "project_archived", not archived, archived)
        if archived and task.archived_at is None and task.status not in CLOSED:
            await _tell_blocked(session, ctx, task, entry)
    await _commit(session, ctx, project, *tasks)
    await session.refresh(project)
    return project


async def archive_project(session: AsyncSession, ctx: Context, ref: str) -> Project:
    """Admins only. The Project and its Tasks leave normal views, and its Tasks become read-only."""
    return await _set_project_archived(session, ctx, ref, True)


async def unarchive_project(session: AsyncSession, ctx: Context, ref: str) -> Project:
    return await _set_project_archived(session, ctx, ref, False)


async def delete_project(session: AsyncSession, ctx: Context, ref: str) -> Project:
    """Admins only, and web only: the Project and everything in it, gone for good.

    Its key's numbers stay used (see identifier_numbers), so a Project that
    takes the key later never hands out an identifier that meant something else.
    """
    _require_admin(ctx, "Only an admin can delete a project permanently. Archive it instead.")
    _require_web(ctx, "Projects can be deleted permanently")
    project = await _find_project(session, ctx, ref)
    await session.delete(project)
    await _commit(session, ctx, project)
    return project


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------
_NOT_A_MEMBER = "You are signed in, but not a member of this workspace."


def _active(member: Member | None) -> Member:
    """The Member, if they may act; refused if missing or Deactivated."""
    if member is None:
        raise NotAMember(_NOT_A_MEMBER)
    if member.deactivated_at is not None:
        raise NotAMember("Your membership of this workspace has been deactivated.")
    return member


async def _by_auth_user(session: AsyncSession, auth_user_id: uuid.UUID) -> Member | None:
    return await session.scalar(select(Member).where(Member.auth_user_id == auth_user_id))


async def join(session: AsyncSession, ctx: Context, identity: Identity, request: JoinRequest) -> Member:
    """Make a signed-in person a Member: the first becomes the Workspace's Admin.

    Someone who already is a Member gets their Member back, unchanged.
    """
    existing = await _by_auth_user(session, identity.auth_user_id)
    if existing is not None:
        return _active(existing)

    # Locked, so the same Invitation can't be accepted twice at once.
    invitation = await session.scalar(
        select(Invitation)
        .where(Invitation.email == identity.email.lower(), Invitation.status == InvitationStatus.pending)
        .with_for_update()
    )
    if invitation is not None:
        invitation.status = InvitationStatus.accepted
        invitation.decided_at = ctx.now()
        return await _add_member(session, invitation.workspace_id, identity, request, MemberRole.member)

    # Only a verified Supabase identity may claim a reserved first admin slot.
    owner = get_settings().bootstrap_admin_email.strip().lower()
    if owner and identity.email.strip().lower() != owner:
        raise NotInvited(identity.email)

    # The Workspace may exist before anyone joins (the demo seed makes one).
    # Locked, so two people signing up at once can't both be first.
    workspace = await session.scalar(select(Workspace).with_for_update())
    if workspace is None:
        workspace = Workspace()
        session.add(workspace)
        try:
            await session.flush()
        except IntegrityError:
            # Someone else became the first Member a moment ago.
            await session.rollback()
            raise NotInvited(identity.email) from None
    elif await session.scalar(select(func.count()).select_from(Member).where(Member.workspace_id == workspace.id)):
        raise NotInvited(identity.email)

    return await _add_member(session, workspace.id, identity, request, MemberRole.admin)


async def _add_member(
    session: AsyncSession, workspace_id: uuid.UUID, identity: Identity, request: JoinRequest, role: MemberRole
) -> Member:
    member = Member(
        workspace_id=workspace_id,
        auth_user_id=identity.auth_user_id,
        email=identity.email,
        display_name=request.display_name,
        role=role,
        timezone=request.timezone,
    )
    session.add(member)
    await session.commit()
    await session.refresh(member)
    return member


async def member_for(session: AsyncSession, ctx: Context, auth_user_id: uuid.UUID) -> Member:
    """The active Member a Supabase Auth user signs in as."""
    return _active(await _by_auth_user(session, auth_user_id))


def _require_actor(ctx: Context) -> Member:
    if ctx.actor is None:
        raise NotAMember("Sign in first.")
    return ctx.actor


def _require_web(ctx: Context, what: str) -> None:
    """Some changes can't be undone or reach too far to leave to an AI, even acting for an Admin."""
    if ctx.source is Source.claude:
        raise NotPermitted(f"{what} only in the web app, not through Claude.")


def _require_admin(ctx: Context, refusal: str = "Only an admin can do that.") -> Member:
    actor = _require_actor(ctx)
    if actor.role is not MemberRole.admin:
        raise NotPermitted(refusal)
    return actor


async def update_profile(session: AsyncSession, ctx: Context, payload: ProfileUpdate) -> Member:
    """Change the Actor's own display name or timezone."""
    actor = _require_actor(ctx)
    # The Actor may have been loaded by another session; change this session's copy.
    member = _active(await session.get(Member, actor.id))

    for field, value in payload.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(member, field, value)
    await session.commit()
    await session.refresh(member)
    return member


async def list_members(session: AsyncSession, ctx: Context, *, active_only: bool = False) -> list[Member]:
    """Everyone in the Workspace, Deactivated Members included (marked by `deactivated_at`).

    With `active_only`, just those who can act and be assigned.
    """
    actor = _require_actor(ctx)
    stmt = select(Member).where(Member.workspace_id == actor.workspace_id).order_by(Member.display_name)
    if active_only:
        stmt = stmt.where(Member.deactivated_at.is_(None))
    return list(await session.scalars(stmt))


async def _workspace_member(
    session: AsyncSession, admin: Member, member_id: uuid.UUID, *, lock: bool = False
) -> Member:
    member = await session.get(Member, member_id, with_for_update=lock, populate_existing=lock)
    if member is None or member.workspace_id != admin.workspace_id:
        raise MemberNotFound(member_id)
    return member


async def _keep_an_admin(session: AsyncSession, admin: Member, losing: Member) -> None:
    """Refuse if `losing` is the Workspace's last active Admin.

    The active Admins are locked while counting, so two Admins demoting each
    other at the same moment can't leave nobody in charge.
    """
    if losing.role is not MemberRole.admin or losing.deactivated_at is not None:
        return
    admins = await session.scalars(
        select(Member.id)
        .where(
            Member.workspace_id == admin.workspace_id,
            Member.role == MemberRole.admin,
            Member.deactivated_at.is_(None),
        )
        .with_for_update()
    )
    if len(list(admins)) <= 1:
        raise LastAdmin("The workspace needs at least one active admin. Make someone else an admin first.")


async def set_role(session: AsyncSession, ctx: Context, member_id: uuid.UUID, role: MemberRole) -> Member:
    admin = _require_admin(ctx)
    member = await _workspace_member(session, admin, member_id)
    if member.deactivated_at is not None:
        raise NotPermitted(f"{member.display_name} is deactivated; their role can't be changed.")
    if role is not MemberRole.admin:
        await _keep_an_admin(session, admin, member)
    member.role = role
    await session.commit()
    await session.refresh(member)
    return member


async def deactivate(session: AsyncSession, ctx: Context, member_id: uuid.UUID) -> Member:
    """Stop someone signing in, on the web or through Claude. Their Activity stays under their name.

    They stop being an Assignee of every Open Task, each removal recorded in
    that Task's Activity; Closed Tasks keep them, as a record of who did the work.
    """
    admin = _require_admin(ctx)
    # Locked first, so an assignment in flight either finishes before the
    # cleanup below (which then sees it) or waits and is refused.
    member = await _workspace_member(session, admin, member_id, lock=True)
    await _keep_an_admin(session, admin, member)
    if member.deactivated_at is None:
        member.deactivated_at = ctx.now()
        open_tasks = list(
            await session.scalars(
                select(Task)
                .where(Task.assignees.any(Member.id == member.id), Task.status.not_in(CLOSED))
                .with_for_update(of=Task)
            )
        )
        for task in open_tasks:
            await _set_assignees(session, ctx, task, [m for m in task.assignees if m.id != member.id])
        await _commit(session, ctx, *open_tasks)
        await session.refresh(member)
    return member


# ---------------------------------------------------------------------------
# Invitations
# ---------------------------------------------------------------------------
async def invite(session: AsyncSession, ctx: Context, payload: InvitationCreate) -> Invitation:
    """Invite an address to the Workspace and email them. Re-inviting sends the email again."""
    admin = _require_admin(ctx)
    if await session.scalar(select(Member).where(func.lower(Member.email) == payload.email)):
        raise AlreadyAMember(payload.email)

    invitation = await session.scalar(
        select(Invitation).where(
            Invitation.workspace_id == admin.workspace_id,
            Invitation.email == payload.email,
            Invitation.status == InvitationStatus.pending,
        )
    )
    if invitation is None:
        invitation = Invitation(workspace_id=admin.workspace_id, email=payload.email, invited_by=admin.id)
        session.add(invitation)
        await session.commit()
        await session.refresh(invitation)

    await ctx.mailer.send_invitation(invitation.email)
    return invitation


async def pending_invitations(session: AsyncSession, ctx: Context) -> list[Invitation]:
    admin = _require_admin(ctx)
    rows = await session.scalars(
        select(Invitation)
        .where(Invitation.workspace_id == admin.workspace_id, Invitation.status == InvitationStatus.pending)
        .order_by(Invitation.created_at.desc())
    )
    return list(rows)


async def revoke_invitation(session: AsyncSession, ctx: Context, invitation_id: uuid.UUID) -> Invitation:
    admin = _require_admin(ctx)
    invitation = await session.get(Invitation, invitation_id)
    if invitation is None or invitation.workspace_id != admin.workspace_id:
        raise InvitationNotFound(invitation_id)
    if invitation.status is InvitationStatus.pending:
        invitation.status = InvitationStatus.revoked
        invitation.decided_at = ctx.now()
        await session.commit()
    return invitation
