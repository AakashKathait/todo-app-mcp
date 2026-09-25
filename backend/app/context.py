"""What every service call needs to know besides its arguments.

A service function never reads the system clock, and never decides for itself
who is asking or where to announce a change. It takes a `Context` that says so.
The REST router and the MCP tools each build one per call; tests build their
own with a fixed clock and a recording publisher.
"""

from __future__ import annotations

import datetime as dt
import enum
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol
from zoneinfo import ZoneInfo

if TYPE_CHECKING:
    from app.models import Member


class Source(str, enum.Enum):
    """The front door a change came through."""

    web = "web"
    claude = "claude"


class Clock(Protocol):
    def now(self) -> dt.datetime:
        """The current instant, timezone-aware."""
        ...


class Publisher(Protocol):
    async def announce(
        self, task_ids: Collection[uuid.UUID], project_ids: Collection[uuid.UUID]
    ) -> None:
        """Tell open clients these Tasks and Projects changed."""
        ...


class EmailNotSent(RuntimeError):
    """A Mailer couldn't deliver. What was being sent is still saved."""


class Mailer(Protocol):
    async def send_invitation(self, email: str) -> None:
        """Email someone their Invitation to the Workspace. Raises EmailNotSent."""
        ...


class SystemClock:
    def now(self) -> dt.datetime:
        return dt.datetime.now(dt.UTC)


class NullPublisher:
    async def announce(
        self, task_ids: Collection[uuid.UUID], project_ids: Collection[uuid.UUID]
    ) -> None:
        return None


class NullMailer:
    async def send_invitation(self, email: str) -> None:
        return None


@dataclass(frozen=True)
class Context:
    source: Source
    clock: Clock
    publisher: Publisher
    mailer: Mailer
    # Whose calendar "today" is read from: the Actor's, once there is one.
    timezone: dt.tzinfo
    # The Member on whose behalf the call is made. None only while someone is
    # joining; changing anything needs an Actor.
    actor: Member | None = None

    def now(self) -> dt.datetime:
        return self.clock.now()

    def today(self) -> dt.date:
        return self.clock.now().astimezone(self.timezone).date()


@dataclass
class Runtime:
    """The process-wide collaborators the adapters build contexts from.

    One mutable spot, so tests can swap in a fixed clock and recording
    doubles without reaching into the adapters.
    """

    clock: Clock
    publisher: Publisher
    mailer: Mailer


runtime = Runtime(clock=SystemClock(), publisher=NullPublisher(), mailer=NullMailer())


def _server_timezone() -> dt.tzinfo:
    # Only used when nobody is signed in.
    return dt.datetime.now().astimezone().tzinfo or dt.UTC


def make_context(source: Source, actor: Member | None = None) -> Context:
    return Context(
        source=source,
        clock=runtime.clock,
        publisher=runtime.publisher,
        mailer=runtime.mailer,
        timezone=ZoneInfo(actor.timezone) if actor is not None else _server_timezone(),
        actor=actor,
    )
