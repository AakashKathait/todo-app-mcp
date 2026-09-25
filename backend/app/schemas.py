"""Pydantic request / response models shared by the REST API and MCP tools."""

from __future__ import annotations

import datetime as dt
import uuid
import zoneinfo
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.context import Source
from app.models import ActivityKind, InvitationStatus, MemberRole, NotificationKind, TaskPriority, TaskStatus

Title = Annotated[str, Field(min_length=1, max_length=500)]


def _strip_required(value: str) -> str:
    stripped = value.strip()
    if not stripped:
        raise ValueError("cannot be blank")
    return stripped


def _known_timezone(value: str) -> str:
    try:
        zoneinfo.ZoneInfo(value)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"{value!r} is not a known timezone; use an IANA name such as 'Asia/Kolkata'") from None
    return value


DisplayName = Annotated[str, Field(min_length=1, max_length=100), AfterValidator(_strip_required)]
Timezone = Annotated[str, AfterValidator(_known_timezone)]


def _project_key(value: str) -> str:
    key = value.strip().upper()
    if not (2 <= len(key) <= 5 and key.isascii() and key.isalpha()):
        raise ValueError(f"{value!r} isn't a valid project key: use 2–5 letters, such as WEB or OPS")
    return key


ProjectKey = Annotated[str, AfterValidator(_project_key)]
ProjectName = Annotated[str, Field(min_length=1, max_length=100), AfterValidator(_strip_required)]

# A Task, named by its Task identifier (WEB-42) or its id.
TaskRef = uuid.UUID | str


class MemberRef(BaseModel):
    """A Member as other records show them: an Actor, an Assignee."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str
    deactivated_at: dt.datetime | None


def _clean_tags(tags: list[str] | None) -> list[str]:
    """Lowercase, trim, de-duplicate — order preserved."""
    if not tags:
        return []
    seen: dict[str, None] = {}
    for tag in tags:
        cleaned = tag.strip().lower()
        if cleaned:
            seen.setdefault(cleaned, None)
    return list(seen)


class TaskSummary(BaseModel):
    """Enough of a Task to show and link to it."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    identifier: str
    project_id: uuid.UUID
    project_key: str
    title: str


class SubtaskRead(TaskSummary):
    """A Subtask as its parent shows it."""

    status: TaskStatus
    priority: TaskPriority
    assignees: list[MemberRef]
    archived: bool


class DependencyRead(TaskSummary):
    """A blocker or a blocked Task, as a Dependency shows it."""

    status: TaskStatus
    archived: bool
    blocks_now: bool = Field(description="True while it's Open and not Archived, so what it blocks is Blocked.")


class ChecklistItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    text: str
    checked: bool
    position: int = Field(description="0 for the first item.")


ChecklistText = Annotated[str, Field(min_length=1, max_length=500), AfterValidator(_strip_required)]


class ChecklistChange(BaseModel):
    """One change to a Task's Checklist. `set_checklist` applies a list of them, all or none."""

    op: Literal["add", "edit", "check", "uncheck", "move", "remove"]
    id: uuid.UUID | None = Field(default=None, description="The item to change (every op except add).")
    text: ChecklistText | None = Field(default=None, description="For add and edit.")
    position: int | None = Field(
        default=None, ge=0, description="For move (required) and add (optional; default the end). 0 is the top."
    )

    @model_validator(mode="after")
    def _has_what_it_needs(self) -> ChecklistChange:
        needs = {
            "add": ("text",),
            "edit": ("id", "text"),
            "check": ("id",),
            "uncheck": ("id",),
            "move": ("id", "position"),
            "remove": ("id",),
        }[self.op]
        missing = [field for field in needs if getattr(self, field) is None]
        if missing:
            raise ValueError(f"'{self.op}' needs {' and '.join(missing)}")
        return self


class ChecklistUpdate(BaseModel):
    changes: list[ChecklistChange] = Field(min_length=1)


class TaskCreate(BaseModel):
    project: str | None = Field(
        default=None,
        description="The Project to put it in: its key (e.g. WEB) or its id. Required unless `parent` is given.",
    )
    parent: TaskRef | None = Field(
        default=None,
        description="Make it a Subtask of this Task (identifier or id). It goes in the parent's Project.",
    )
    title: Title = Field(description="What needs doing.")
    description: str | None = Field(default=None, description="Optional longer detail.")
    status: TaskStatus = Field(default=TaskStatus.todo)
    priority: TaskPriority = Field(default=TaskPriority.none)
    due_date: dt.date | None = Field(default=None, description="Due date, YYYY-MM-DD.")
    tags: list[str] = Field(default_factory=list, description="Free-form tags.")
    assignees: list[uuid.UUID] = Field(default_factory=list, description="Member ids of the Assignees.")

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("title cannot be blank")
        return stripped

    @field_validator("tags")
    @classmethod
    def _normalise_tags(cls, value: list[str]) -> list[str]:
        return _clean_tags(value)

    @model_validator(mode="after")
    def _somewhere(self) -> TaskCreate:
        if self.project is None and self.parent is None:
            raise ValueError("a task needs a project (or a parent task, whose project it joins)")
        return self


class TaskUpdate(BaseModel):
    """Every field optional: omitted fields are left untouched."""

    parent: TaskRef | None = Field(
        default=None,
        description="Make it a Subtask of this Task (identifier or id), or null to make it a top-level Task.",
    )
    project: str | None = Field(
        default=None,
        description=(
            "Move the task to this Project (key or id). It gets the next number there; "
            "its current identifier becomes an Identifier alias that keeps resolving to it."
        ),
    )
    title: Title | None = None
    description: str | None = None
    description_version: int | None = Field(
        default=None,
        description=(
            "The `description_version` of the Task you read. Required when changing the "
            "description: if someone has changed it since, the edit is refused as stale."
        ),
    )
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    due_date: dt.date | None = None
    tags: list[str] | None = None
    assignees: list[uuid.UUID] | None = Field(
        default=None, description="Member ids: the complete new set of Assignees ([] for none)."
    )

    @field_validator("title")
    @classmethod
    def _strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not stripped:
            raise ValueError("title cannot be blank")
        return stripped

    @field_validator("tags")
    @classmethod
    def _normalise_tags(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else _clean_tags(value)

    @model_validator(mode="after")
    def _explicit_changes(self) -> TaskUpdate:
        given = self.model_fields_set
        for field in ("project", "title", "status", "priority"):
            if field in given and getattr(self, field) is None:
                raise ValueError(f"{field} always has a value and can't be cleared; change it instead")
        if "description" in given and self.description_version is None:
            raise ValueError(
                "say which version of the description this edit is based on: pass the "
                "task's description_version along with the new description"
            )
        return self


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    identifier: str = Field(description="The Task identifier, e.g. WEB-42.")
    project_id: uuid.UUID
    project_key: str
    title: str
    description: str | None = Field(description="Markdown.")
    description_version: int = Field(description="Pass this back when editing the description.")
    status: TaskStatus
    priority: TaskPriority
    due_date: dt.date | None
    tags: list[str]
    assignees: list[MemberRef]
    parent: TaskSummary | None = Field(description="Set for a Subtask.")
    subtasks: list[SubtaskRead]
    blocked: bool = Field(description="True while at least one blocker is Open and not Archived.")
    blockers: list[DependencyRead] = Field(description="Tasks this one is blocked by.")
    blocking: list[DependencyRead] = Field(description="Tasks this one blocks.")
    checklist: list[ChecklistItemRead]
    created_at: dt.datetime
    updated_at: dt.datetime
    completed_at: dt.datetime | None
    cancelled_at: dt.datetime | None
    archived_at: dt.datetime | None = Field(description="When the task itself was archived.")
    archived: bool = Field(description="True if the task, or its Project, is archived.")


class TaskUpdated(TaskRead):
    """A Task just changed, with anything the person should know about the change."""

    warning: str | None = Field(
        default=None, description="Set when the change went through but deserves a second look, e.g. a Blocked Task started."
    )


class DependencyChange(BaseModel):
    blocked_by: TaskRef = Field(description="The blocker: its Task identifier or id.")


class TaskFilters(BaseModel):
    """Query filters shared by `GET /api/tasks` and the `list_tasks` tool."""

    project: str | None = Field(default=None, description="Only tasks in this Project: its key (e.g. WEB) or id.")
    status: TaskStatus | None = None
    priority: TaskPriority | None = None
    assignee: uuid.UUID | None = Field(default=None, description="Only tasks this Member is an Assignee of.")
    tag: str | None = None
    search: str | None = Field(
        default=None,
        description=(
            "Case-insensitive match on the task identifier, title, tags and description, "
            "ranked by match quality: exact identifier (e.g. WEB-42), exact title, title "
            "prefix, title substring, exact tag, tag substring, then description."
        ),
    )
    due_before: dt.date | None = None
    blocked: bool | None = Field(
        default=None, description="true: only Blocked tasks; false: only ones nothing blocks; omit for both."
    )
    archived: bool | None = Field(
        default=False,
        description=(
            "Archived tasks (and those in Archived Projects) are left out by default. "
            "true: only Archived ones; null: both."
        ),
    )
    closed: bool | None = Field(
        default=None,
        description="true: only Closed (Done or Cancelled) tasks; false: only Open ones; omit for both.",
    )
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class AssigneeLoad(BaseModel):
    """One Assignee's share of the Open work. A shared Task counts once for each of its Assignees."""

    member: MemberRef
    open: int
    overdue: int


class TaskStats(BaseModel):
    """How the work is going, in the Workspace or one Project. Archived Tasks, and those in Archived Projects, are left out."""

    project_key: str | None = Field(description="The Project these cover, or null for the whole Workspace.")
    total: int
    open: int = Field(description="Tasks that are neither Done nor Cancelled.")
    by_status: dict[str, int] = Field(description="Every Status, including those with no tasks.")
    by_priority: dict[str, int] = Field(description="Every Priority, most urgent first.")
    overdue: int = Field(description="Open tasks due before today.")
    due_today: int = Field(description="Open tasks due today.")
    blocked: int = Field(description="Open tasks that are Blocked.")
    completed_last_7_days: int = Field(
        description="Tasks that became Done in the last seven days, today included. Cancelled never counts."
    )
    by_assignee: list[AssigneeLoad] = Field(description="Open and overdue work per Assignee, by name.")
    top_tags: dict[str, int]


class MyTasksRead(BaseModel):
    """A Member's Open, non-Archived Tasks and Subtasks from every Project, by when they're due."""

    today: dt.date = Field(description="Today in the Member's timezone: what the groups are measured against.")
    overdue: list[TaskRead] = Field(description="Due before today, oldest first.")
    due_today: list[TaskRead]
    upcoming: list[TaskRead] = Field(description="Due after today, soonest first.")
    no_date: list[TaskRead]


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------
class ProjectCreate(BaseModel):
    name: ProjectName
    key: ProjectKey = Field(description="2–5 letters, e.g. WEB. Prefixes the Project's Task identifiers.")
    description: str | None = Field(default=None, description="Markdown.")


class ProjectUpdate(BaseModel):
    """Admins only. Every field optional: omitted fields are left untouched."""

    name: ProjectName | None = None
    key: ProjectKey | None = Field(
        default=None,
        description=(
            "A new key. Every Task keeps its number under the new key, and its current "
            "identifier becomes an Identifier alias that keeps resolving to it."
        ),
    )
    description: str | None = Field(default=None, description="Markdown.")

    @model_validator(mode="after")
    def _explicit_changes(self) -> ProjectUpdate:
        for field in ("name", "key"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"a project always has a {field}; change it instead")
        return self


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    key: str
    description: str | None
    created_at: dt.datetime
    archived_at: dt.datetime | None


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------
class Identity(BaseModel):
    """Who Supabase Auth says is asking: not yet necessarily a Member."""

    auth_user_id: uuid.UUID
    email: str


class JoinRequest(BaseModel):
    display_name: DisplayName
    timezone: Timezone = "UTC"


class ProfileUpdate(BaseModel):
    """Every field optional: omitted fields are left untouched."""

    display_name: DisplayName | None = None
    timezone: Timezone | None = None


class RoleUpdate(BaseModel):
    role: MemberRole


class MemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    role: MemberRole
    timezone: str
    created_at: dt.datetime
    deactivated_at: dt.datetime | None


# ---------------------------------------------------------------------------
# Invitations
# ---------------------------------------------------------------------------
def _email(value: str) -> str:
    cleaned = value.strip().lower()
    local, at, domain = cleaned.partition("@")
    if not (local and at and "." in domain):
        raise ValueError(f"{value!r} doesn't look like an email address")
    return cleaned


Email = Annotated[str, Field(max_length=320), AfterValidator(_email)]


class InvitationCreate(BaseModel):
    email: Email


class InvitationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    status: InvitationStatus
    created_at: dt.datetime


# ---------------------------------------------------------------------------
# Comments
# ---------------------------------------------------------------------------
CommentBody = Annotated[str, Field(min_length=1, max_length=20_000), AfterValidator(_strip_required)]


class CommentCreate(BaseModel):
    body: CommentBody = Field(description="Markdown.")


class CommentUpdate(BaseModel):
    body: CommentBody = Field(description="Markdown. Replaces the Comment's text.")


class CommentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_id: uuid.UUID
    author_id: uuid.UUID
    source: Source = Field(description="'claude' when Claude posted it for its author.")
    body: str | None = Field(description="Markdown; null once the Comment is deleted.")
    created_at: dt.datetime
    edited_at: dt.datetime | None = Field(description="Set when the author has edited it.")
    deleted_at: dt.datetime | None


# ---------------------------------------------------------------------------
# Activity
# ---------------------------------------------------------------------------
class ActivityRead(BaseModel):
    """One entry in a Task's Activity: who did what, and through which front door."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: ActivityKind
    field: str | None = Field(description="For 'changed': the field that changed.")
    comment: CommentRead | None = Field(description="For 'commented': the Comment.")
    before: object | None
    after: object | None
    actor: MemberRef
    source: Source = Field(description="'web' or 'claude' — the front door the change came through.")
    created_at: dt.datetime
    last_merged_at: dt.datetime = Field(description="Latest edit folded into this entry.")


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------
class NotificationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: NotificationKind
    task: TaskSummary
    activity: ActivityRead = Field(description="The Activity entry that caused it.")
    created_at: dt.datetime
    read_at: dt.datetime | None


class UnreadCount(BaseModel):
    unread: int


class MarkRead(BaseModel):
    ids: list[uuid.UUID] | None = Field(default=None, description="Which to mark read; omit for all of them.")
