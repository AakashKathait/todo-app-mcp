"""SQLAlchemy models mirroring the schema in supabase/migrations/ (ADR 0003)."""

from __future__ import annotations

import datetime as dt
import enum
import uuid

from sqlalchemy import (
    BigInteger,
    and_,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Identity,
    Integer,
    String,
    Table,
    Text,
    exists,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.context import Source
from app.db import Base


class TaskStatus(str, enum.Enum):
    backlog = "backlog"
    todo = "todo"
    in_progress = "in_progress"
    in_review = "in_review"
    done = "done"
    cancelled = "cancelled"


# Done and Cancelled; every other Status is Open.
CLOSED = frozenset({TaskStatus.done, TaskStatus.cancelled})


class TaskPriority(str, enum.Enum):
    """None means nobody has triaged the Task yet."""

    none = "none"
    low = "low"
    medium = "medium"
    high = "high"
    urgent = "urgent"


class MemberRole(str, enum.Enum):
    admin = "admin"
    member = "member"


class Workspace(Base):
    __tablename__ = "workspaces"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Member(Base):
    __tablename__ = "members"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False
    )
    auth_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[MemberRole] = mapped_column(
        Enum(MemberRole, name="member_role", native_enum=True, create_type=False),
        nullable=False,
        default=MemberRole.member,
        server_default="member",
    )
    timezone: Mapped[str] = mapped_column(Text, nullable=False, default="UTC", server_default="UTC")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    deactivated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Member {self.id} {self.role.value} {self.email!r}>"


class InvitationStatus(str, enum.Enum):
    pending = "pending"
    accepted = "accepted"
    revoked = "revoked"


class Invitation(Base):
    __tablename__ = "invitations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False
    )
    email: Mapped[str] = mapped_column(Text, nullable=False)
    invited_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("members.id"), nullable=False
    )
    status: Mapped[InvitationStatus] = mapped_column(
        Enum(InvitationStatus, name="invitation_status", native_enum=True, create_type=False),
        nullable=False,
        default=InvitationStatus.pending,
        server_default="pending",
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    decided_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    key: Mapped[str] = mapped_column(Text, nullable=False)
    # The number the next Task in this Project gets. Only ever goes up.
    next_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    archived_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Project {self.key} {self.name!r}>"


# Assignees: which Members are responsible for which Tasks.
task_assignees = Table(
    "task_assignees",
    Base.metadata,
    Column("task_id", UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("member_id", UUID(as_uuid=True), ForeignKey("members.id"), primary_key=True),
)


# Dependencies: `blocked_id` is blocked by `blocker_id`.
dependencies = Table(
    "dependencies",
    Base.metadata,
    Column("blocker_id", UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("blocked_id", UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
)


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    # Set for a Subtask: its parent, in the same Project, never itself a Subtask.
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=True
    )
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Moves on with every change to the Description; edits name the version they read.
    description_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    status: Mapped[TaskStatus] = mapped_column(
        Enum(TaskStatus, name="task_status", native_enum=True, create_type=False),
        nullable=False,
        default=TaskStatus.todo,
        server_default="todo",
    )
    priority: Mapped[TaskPriority] = mapped_column(
        Enum(TaskPriority, name="task_priority", native_enum=True, create_type=False),
        nullable=False,
        default=TaskPriority.none,
        server_default="none",
    )
    due_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    tags: Mapped[list[str]] = mapped_column(
        ARRAY(Text), nullable=False, default=list, server_default="{}"
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Both kept in step with the Status by the database (see the migrations).
    completed_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archived_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Always loaded with the Task: its identifier needs the Project's key.
    project: Mapped[Project] = relationship(lazy="joined", innerjoin=True)
    assignees: Mapped[list[Member]] = relationship(
        secondary=task_assignees, lazy="selectin", order_by=Member.display_name
    )
    # Checklist items, in their manual order.
    checklist: Mapped[list[ChecklistItem]] = relationship(
        lazy="selectin",
        order_by=lambda: ChecklistItem.position,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # Its family (parent, subtasks, blockers, blocking) is not mapped: Tasks that
    # point at each other are more than the ORM's loaders handle reliably. The
    # service attaches them to every Task it reads (service._with_family), and
    # the database's foreign keys cascade deletes.

    @property
    def archived(self) -> bool:
        """Archived itself, or in an Archived Project: either way, out of normal views."""
        return self.archived_at is not None or self.project.archived_at is not None

    @property
    def project_key(self) -> str:
        return self.project.key

    @property
    def identifier(self) -> str:
        """The Task identifier, e.g. WEB-42. Its prefix is always the current Project's key."""
        return f"{self.project.key}-{self.number}"

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<Task {self.identifier} {self.status.value} {self.title!r}>"


def _blocks_now(task) -> object:
    """SQL: this Task (the tasks table or an alias) holds up what it blocks: Open, not Archived, not in an Archived Project."""
    project = Project.__table__.alias()
    return and_(
        task.c.status.not_in(list(CLOSED)),
        task.c.archived_at.is_(None),
        exists().where(project.c.id == task.c.project_id, project.c.archived_at.is_(None)).correlate_except(project),
    )


# Blocked (see CONTEXT.md) is never stored: it is read with every Task, as "at
# least one blocker holds it up". Whether a Task holds up what it blocks is read
# too, so neither rule is ever worked out a second time. The same expressions
# filter lists, so what's shown and what's filtered agree.
Task.blocks_now = column_property(_blocks_now(Task.__table__))
_blocker = Task.__table__.alias("blocker")
Task.blocked = column_property(
    exists()
    .where(dependencies.c.blocked_id == Task.id, _blocker.c.id == dependencies.c.blocker_id, _blocks_now(_blocker))
    .correlate_except(dependencies, _blocker),
)


class ChecklistItem(Base):
    """A tick-box item inside a Task, with no Status beyond checked or not."""

    __tablename__ = "checklist_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    checked: Mapped[bool] = mapped_column(nullable=False, default=False, server_default="false")
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IdentifierAlias(Base):
    """A Task identifier the Task used to have, before a move or a Project key change."""

    __tablename__ = "identifier_aliases"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class IdentifierNumber(Base):
    """The highest Task number ever used under a Project key, so none is ever used twice."""

    __tablename__ = "identifier_numbers"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("workspaces.id"), primary_key=True
    )
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    last_number: Mapped[int] = mapped_column(Integer, nullable=False)


class ActivityKind(str, enum.Enum):
    created = "created"
    changed = "changed"
    commented = "commented"


class Comment(Base):
    __tablename__ = "comments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    author_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("members.id"), nullable=False
    )
    source: Mapped[Source] = mapped_column(
        Enum(Source, name="change_source", native_enum=True, create_type=False), nullable=False
    )
    # Markdown. None once the Comment is deleted.
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    edited_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Activity(Base):
    __tablename__ = "activity"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    # Recording order; timestamps can tie. Assigned by the database.
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("members.id"), nullable=False
    )
    source: Mapped[Source] = mapped_column(
        Enum(Source, name="change_source", native_enum=True, create_type=False), nullable=False
    )
    kind: Mapped[ActivityKind] = mapped_column(
        Enum(ActivityKind, name="activity_kind", native_enum=True, create_type=False), nullable=False
    )
    field: Mapped[str | None] = mapped_column(Text, nullable=True)
    before: Mapped[object | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    after: Mapped[object | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_merged_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # For 'commented': the Comment this entry shows.
    comment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("comments.id", ondelete="CASCADE"), nullable=True
    )

    actor: Mapped[Member] = relationship(lazy="raise")
    comment: Mapped[Comment | None] = relationship(lazy="raise")


class NotificationKind(str, enum.Enum):
    assigned = "assigned"
    commented = "commented"
    status_changed = "status_changed"
    mentioned = "mentioned"
    blocker_cleared = "blocker_cleared"


class Notification(Base):
    """Something on a Task that needs a Member's attention. Never about their own change."""

    __tablename__ = "notifications"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    recipient_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("members.id", ondelete="CASCADE"), nullable=False
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    # The Activity entry that caused it.
    activity_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("activity.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[NotificationKind] = mapped_column(
        Enum(NotificationKind, name="notification_kind", native_enum=True, create_type=False), nullable=False
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    read_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    task: Mapped[Task] = relationship(lazy="raise")
    activity: Mapped[Activity] = relationship(lazy="raise")
