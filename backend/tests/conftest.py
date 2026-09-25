"""Shared fixtures. Tests drive the service layer (and, thinly, the MCP tools).

Every test starts from empty tables. That is only safe against a disposable
database, so the run is refused unless the configured database's name ends in
`_test` — checked here, before any fixture can touch a table, as well as in
scripts/test.sh.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from collections.abc import AsyncIterator, Collection
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app import db, models, service  # noqa: F401  (models registers the tables on Base)
from app.config import get_settings
from app.context import Context, Source, runtime
from app.schemas import Identity, InvitationCreate, JoinRequest, ProjectCreate

_database = make_url(get_settings().database_url).database or ""
if not _database.endswith("_test"):
    pytest.exit(
        f"Refusing to run: DATABASE_URL points at {_database!r}, not a *_test database. "
        "Run the tests through scripts/test.sh.",
        returncode=2,
    )


class FixedClock:
    """A clock that says whatever the test tells it to."""

    def __init__(self, now: dt.datetime) -> None:
        self.current = now

    def now(self) -> dt.datetime:
        return self.current


class RecordingPublisher:
    """Keeps every announcement instead of sending it anywhere.

    Task ids and Project ids are kept apart, each list growing only when an
    announcement named some.
    """

    def __init__(self) -> None:
        self.announced: list[set[uuid.UUID]] = []
        self.announced_projects: list[set[uuid.UUID]] = []

    async def announce(self, task_ids: Collection[uuid.UUID], project_ids: Collection[uuid.UUID]) -> None:
        if task_ids:
            self.announced.append(set(task_ids))
        if project_ids:
            self.announced_projects.append(set(project_ids))

    def clear(self) -> None:
        self.announced.clear()
        self.announced_projects.clear()


class RecordingMailer:
    """Keeps every email it was asked to send."""

    def __init__(self) -> None:
        self.invited: list[str] = []

    async def send_invitation(self, email: str) -> None:
        self.invited.append(email)


# 10:00 UTC on a Wednesday: the same calendar day in UTC and Asia/Kolkata.
FIXED_NOW = dt.datetime(2026, 3, 4, 10, 0, tzinfo=dt.UTC)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(FIXED_NOW)


@pytest.fixture
def publisher() -> RecordingPublisher:
    return RecordingPublisher()


@pytest.fixture
def mailer() -> RecordingMailer:
    return RecordingMailer()


@pytest.fixture(autouse=True)
def _runtime(clock: FixedClock, publisher: RecordingPublisher, mailer: RecordingMailer):
    """Point the app's process-wide collaborators at the test doubles."""
    saved = (runtime.clock, runtime.publisher, runtime.mailer)
    runtime.clock, runtime.publisher, runtime.mailer = clock, publisher, mailer
    yield
    runtime.clock, runtime.publisher, runtime.mailer = saved


def _context(clock, publisher, mailer, actor=None) -> Context:
    return Context(
        source=Source.web,
        clock=clock,
        publisher=publisher,
        mailer=mailer,
        timezone=ZoneInfo("UTC"),
        actor=actor,
    )


@pytest.fixture
def ctx(clock: FixedClock, publisher: RecordingPublisher, mailer: RecordingMailer) -> Context:
    """Nobody signed in: enough for joining, not for changing Tasks."""
    return _context(clock, publisher, mailer)


@pytest.fixture
async def as_ana(
    session: AsyncSession, clock: FixedClock, publisher: RecordingPublisher, mailer: RecordingMailer
) -> Context:
    """Acting as Ana, the Workspace's first Admin. Every Task change needs an Actor.

    Every Task needs a Project, so there is one to put them in: "Website", WEB.
    """
    identity = Identity(auth_user_id=uuid.uuid4(), email="ana@example.com")
    ana = await service.join(session, _context(clock, publisher, mailer), identity, JoinRequest(display_name="Ana"))
    as_ana = _context(clock, publisher, mailer, actor=ana)
    await service.create_project(session, as_ana, ProjectCreate(name="Website", key="WEB"))
    publisher.clear()
    return as_ana


@pytest.fixture
async def as_bo(session: AsyncSession, as_ana: Context) -> Context:
    """Acting as Bo: a Member Ana invited, not an Admin."""
    await service.invite(session, as_ana, InvitationCreate(email="bo@example.com"))
    identity = Identity(auth_user_id=uuid.uuid4(), email="bo@example.com")
    bo = await service.join(session, as_ana, identity, JoinRequest(display_name="Bo"))
    return dataclasses.replace(as_ana, actor=bo)


@pytest.fixture(autouse=True)
async def _empty_tables() -> None:
    tables = ", ".join(f"public.{table.name}" for table in db.Base.metadata.sorted_tables)
    async with db.get_engine().begin() as conn:
        await conn.execute(text(f"truncate {tables} restart identity cascade"))


@pytest.fixture
async def session() -> AsyncIterator[AsyncSession]:
    async with db.session_scope() as session:
        yield session


@pytest.fixture(scope="session", autouse=True)
async def _dispose_engine() -> AsyncIterator[None]:
    yield
    await db.dispose()
