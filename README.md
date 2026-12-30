# Task Manager

Manage a team’s projects in a Next.js Kanban board or ask Claude to do it through the Model Context Protocol (MCP). Both clients work on the same tasks. The activity history shows who made each change and whether they used Claude.

[Try the guest board](https://task-manager-aakash.vercel.app/demo) with sample tasks. The demo runs in your browser. Sign-in and Claude integration require a configured backend.

[Local setup](#1-database-supabase-cli) · [Connect Claude](#4-connect-claude) · [Tests](#6-tests) · [Tool reference](#mcp-surface) · [Deployment](#deploying)

## Try one task across both clients

After setup, open the seeded **START** project in your browser. Connect Claude as the same member and ask it to do the following.

> Create a task called “Rehearse the demo” in START, assign it to me, and add a checklist for slides and audio.

Find the new task on the board. Check off **slides** in the browser, then ask Claude which checklist items remain on that task. Open the activity history to compare the two edits. For live updates, set `SUPABASE_SECRET_KEY` in the backend as described in [Frontend](#3-frontend).

## Architecture

```mermaid
flowchart TD
    Web["Next.js board"] -->|HTTP| REST["REST routes"]
    Claude["Claude"] -->|Streamable HTTP| MCP["MCP endpoint /mcp"]
    subgraph API["FastAPI"]
        REST --> Service["Task service"]
        MCP --> Service
    end
    Service -->|SQLAlchemy| DB[(PostgreSQL)]
    Service -->|Changed IDs| Live["Supabase Realtime"]
    Live -->|Refresh affected records| Web
```

The [REST routes](backend/app/routers) and [17 MCP tools](backend/app/mcp_server.py) call the same [Python service](backend/app/service.py). The service checks membership and applies task rules. Supabase Auth handles sign-in and OAuth for Claude.

| What can go wrong | How Task Manager handles it |
| --- | --- |
| Two people edit a description at once | A version check rejects the stale edit. The browser shows both versions, and Claude gets instructions to reread the task. |
| A project move breaks an old reference | The previous identifier still resolves to the task. |
| A checklist update contains one invalid change | The service applies all changes together or leaves the checklist intact. |
| A member loses access | The service rejects further actions through either client and preserves the member’s past activity. |

See the [MCP integration tests](backend/tests/test_mcp_tools.py), [domain glossary](CONTEXT.md) and [architecture decisions](docs/adr) for examples and design rationale.

## Layout

| Path | What it is |
| --- | --- |
| `supabase/migrations/` | Schema as plain SQL migrations, applied by the Supabase CLI |
| `supabase/seed.sql` | Demo rows, loaded by `supabase db reset` |
| `backend/app/service.py` | All the rules — the shared core |
| `backend/app/routers/` | REST API for the web app |
| `backend/app/mcp_server.py` | MCP tools, resources and a prompt |
| `backend/app/main.py` | FastAPI app that mounts the MCP endpoint at `/mcp` |
| `frontend/` | Next.js 16 App Router UI |
| `.mcp.json` | Project-scoped MCP config, picked up by Claude Code |

---

## 1. Database (Supabase CLI)

You need [Docker](https://www.docker.com/) running, plus the
[Supabase CLI](https://supabase.com/docs/guides/local-development) and
[uv](https://docs.astral.sh/uv/):

```bash
brew install supabase/tap/supabase uv
```

From the repo root:

```bash
supabase start        # Postgres, Auth and Realtime in Docker; applies migrations and seed
```

The database is at `postgresql://postgres:postgres@127.0.0.1:54322/postgres`,
which is already the default in `backend/.env.example`. Studio is at
<http://127.0.0.1:54323>.

The schema lives in [`supabase/migrations/`](supabase/migrations) as plain SQL,
and the SQLAlchemy models mirror it — they never generate it (see
[ADR 0003](docs/adr/0003-supabase-cli-migrations-not-alembic.md)). To change
the schema, add a migration with `supabase migration new <name>`, write the
SQL, and apply it with `supabase migration up`. `supabase db reset` rebuilds
the local database from scratch: every migration, then the seed.

RLS is enabled on every table with no policies, so the public keys can't read
them. Everything goes through the backend — which means everything Claude does
goes through the same rules the web app does.

## 2. Backend

```bash
cd backend
cp .env.example .env          # already points at the local stack
./run.sh                      # syncs the venv with uv, starts uvicorn
```

Check it:

```bash
curl localhost:8000/health
# {"status":"ok","database":"up","mcp_endpoint":"/mcp","mcp_auth":"oauth"}
```

Interactive API docs are at <http://localhost:8000/docs>.

## 3. Frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

<http://localhost:3000>. Sign-in is Supabase Auth (email and password). The
first person to sign up sets up the workspace and becomes its **Admin**.
Everyone after that needs an **Invitation**: an Admin sends one from
**Members**, Supabase emails a sign-in link, and following it makes the
invitee a Member. Invitees have no password, so they sign in later with
**Email me a sign-in link**. Locally, sign-up needs no email confirmation and
all mail lands in Mailpit at <http://127.0.0.1:54324>. In production, keep
email confirmation on: it's what stops someone signing up with an invited
address they don't own.

Admins also use **Members** to make others admins, and to deactivate people
who have left: a Deactivated Member can't sign in, on the web or through
Claude, but their name stays on their Activity. The last active Admin can't be
demoted or deactivated.

Work lives in **Projects**. Anyone can create one, with a name, a Markdown
description and a **Project key** of 2–5 letters (`WEB`). Every Task belongs to
exactly one Project and gets a permanent **Task identifier** from it —
`WEB-1`, `WEB-2`, … — which works anywhere a Task is expected: in URLs, in
search (searching `WEB-42` puts WEB-42 first), and in everything Claude does.
The seed has one Project, `START`, to try things on.

A Task's **Status** is Backlog, Todo, In progress, In review, Done or
Cancelled, and any Status can change to any other. Done and Cancelled are
*Closed*; Cancelled is kept apart from Done and never counts as completed.
**Priority** is None, Low, Medium, High or Urgent; new Tasks start at None,
meaning nobody has triaged them yet. Lists always come back in the same order,
on the web and for Claude: Status (In review first, Cancelled last), then
Priority, then soonest due date, then newest.

The **Description** is Markdown, rendered safely (raw HTML is dropped). Two
people can't lose each other's Description work: an edit says which version of
the Description it started from, and if someone else saved a newer one in the
meantime the edit is refused. The web editor then shows their version beside
your unsaved text so you can choose; Claude is told to read the Task again.
Edits to other fields apply field by field, last write wins.

A Task can have any number of **Assignees**, or none; filter the list to
anyone's work, or your own. Deactivating someone removes them from every Open
Task (Closed ones keep them, as a record of who did the work).

Every Task keeps its **Activity** (open it from the Task): who created
or changed what, with before and after, and whether it came from the web or
through Claude. Quick successive edits to one field by the same person
through the same front door fold into one entry; Status and Assignee changes
always stand alone. **Comments** live in the Activity too, in Markdown. Only a
Comment's author can edit it (it's then marked edited) or delete it (its text
goes; a "Comment deleted" entry stays). Claude sees the same Activity in
`get_task`, and a Comment Claude posts for you is marked as coming from Claude.

A Task can **move** to another Project (Edit → Project). It takes the next
number there — WEB-42 might become MOB-17 — and its old identifier becomes an
**Identifier alias** that still works everywhere: in links, in search, and for
Claude. Admins can rename a Project or change its key under **Project
settings**; every Task keeps its number under the new key (WEB-42 becomes
SITE-42) and keeps its old identifier as an alias. Moves and key changes show in Activity.

Nothing needs deleting: **Archive** a Task (anyone) or a Project (Admins) and
it leaves the normal lists, search and stats, with its Activity kept. The
**Archived** filter shows archived Tasks, and archived Projects are listed
under the Project list. An archived Project's Tasks are read-only. Admins can
also delete a Task or a Project permanently from the web app, with everything
attached. Numbers are never handed out again, even if a deleted Project's key
is later given to a new one: it carries on numbering where the old one stopped.
Hard delete, re-keying and archiving Projects happen only in the web app; Claude
is refused them even when acting for an Admin.

After sign-in you land on **My tasks**: everything Open that you're an
Assignee of, from every Project, grouped into Overdue, Today, Upcoming and No
date by your own timezone. It updates live. **Projects** is one click away, and
each Project shows its own **stats** (the Project list shows the Workspace's):
Open, Blocked, due today, overdue, done in the last seven days, counts by
Status and Priority, each Assignee's load, and the top Tags. Archived work is left out, and
Cancelled never counts as done.

Open a Task's **Details** to work inside it:

- **Subtasks** — one level of Tasks under a Task, in the same Project, each
  with its own Status, Assignees and due date. A parent can't be Done while a
  Subtask is Open (the refusal lists them); cancelling, moving or archiving a
  parent does the same to its Subtasks.
- **Checklist** — small tick-box items in your own order. **Promote** turns an
  item that grew into real work into a Subtask.
- **Dependencies** — one Task blocked by another, across Projects too. A Task is
  **Blocked** while any blocker is Open; a Dependency that would make a loop is
  refused.
  Starting a Blocked Task still works, with a warning naming its blockers.

Each Project has a **list** and a **Kanban** view. Kanban has one column per
Status; drag a card to change its Status (or use the card's Status menu), and
the same filters apply to both views.

**Notifications** tell you when you're made an Assignee, when you're
**Mentioned** in a Comment (type `@` and pick someone), when a Task you're
assigned to gets a Comment or changes Status, and when one of its blockers is
Closed or archived so you can start — never about your own
changes, including ones Claude made for you. The count in the header updates
live; each Notification opens its Task with the Activity entry that caused it
picked out.

Each Member sets their own timezone under **Profile**; it decides what counts
as today and overdue for them.

The web app updates live: after every write, the backend broadcasts the ids
of the changed Tasks and Projects over Supabase Realtime and open browsers refetch
([ADR 0002](docs/adr/0002-realtime-via-broadcast-from-service-layer.md)).
Anything changed elsewhere — by another Member or by Claude — flashes as it lands.
Set `SUPABASE_SECRET_KEY` in `backend/.env` (`SECRET_KEY` from
`supabase status`) or the backend has no way to broadcast.

## 4. Connect Claude

Open the [in-app MCP guide](https://task-manager-aakash.vercel.app/mcp-guide) for the server URL, setup steps and example prompts. It's also available in the workspace sidebar, on the sign-in page and on the guest board.

Claude connects **as a Member**. `/mcp` is an OAuth resource server; Supabase
Auth is the authorization server
([ADR 0001](docs/adr/0001-supabase-auth-with-oauth-for-mcp.md)). A request
without a token gets a `401` pointing at
`/.well-known/oauth-protected-resource/mcp`, which names Supabase Auth. Claude
registers itself there, sends you to the web app's `/oauth/consent` page to
sign in and approve, and from then on every tool call acts as you — recorded
as your change, made through Claude.

### Claude Code (local, no tunnel)

[`.mcp.json`](.mcp.json) points at `http://localhost:8000/mcp`. Start Claude
Code in this directory, approve the project MCP server, then run `/mcp` and
choose **Authenticate**: a browser opens on the consent page. Sign in as a
Member and click **Allow**.

### claude.ai / Claude Desktop custom connector

Claude's servers, not your laptop, fetch the tokens, so both the app and its
authorization server must be reachable from the internet: use hosted Supabase
and a deployed app (see [Deploying](#deploying)). A tunnel to the backend alone
isn't enough, because the local Supabase Auth stays unreachable.

Then **Settings → Connectors → Add custom connector** with the app's `/mcp`
URL. Claude discovers the rest, and sends you through the consent page the
first time.

Set `MCP_ALLOWED_HOSTS` to the app's hostname once it's stable; it turns on the
DNS-rebinding Host check, which is off by default.

## 5. Try it

With the UI open in one window and Claude in another:

- *"What's in the START project?"*
- *"Set up a project for the Q4 launch."*
- *"Add a high-priority task to rehearse the demo, due Friday, tagged demo."*
  (Claude asks which Project if it isn't clear.)
- *"Assign START-2 to me and mark START-1 done."*
- *"Comment on START-4 with a summary of what's overdue."*
- *"Move START-3 to the Q4 launch project."* — then *"what's START-3?"* still finds it.
- *"Archive everything in the backlog tagged admin."*
- *"Use the plan my day prompt."*

With Realtime configured, each write should appear in the browser without a manual refresh.

## 6. Tests

```bash
backend/scripts/test.sh                          # everything
backend/scripts/test.sh tests/test_tasks.py      # one file; any test-runner args work
```

Tests run against a separate `tasks_test` database on the local stack, never
the one the app uses. The script creates it on first run and applies pending
migrations every run. Every test starts from empty tables, so the script and
the test setup both refuse to run unless the database's name ends in `_test`.
Point `TEST_DATABASE_URL` elsewhere only at another disposable `*_test`
database.

Almost all tests drive the service layer directly, with a fixed clock and a
recording publisher passed in through the service context. A thin set in
`tests/test_mcp_tools.py` calls the MCP tools in-process, the way Claude does.

---

## Deploying

Both halves ship as one Vercel project using [Services](https://vercel.com/docs/services):
a Next.js service and a FastAPI service behind a single domain, wired up in
[`vercel.json`](vercel.json). One domain means the connector URL is just
`https://<your-app>.vercel.app/mcp`, and the browser calls `/api/tasks`
same-origin with no CORS involved.

```
https://your-app.vercel.app
   ├── /mcp          ─┐
   ├── /api/*         ├─ service "api"  → backend/  (FastAPI + MCP)
   ├── /health        │
   └── /*            ─┴─ service "web"  → frontend/ (Next.js)
```

### Guest deployment without a database

Set `NEXT_PUBLIC_GUEST_ONLY=true` on both services, set `SERVERLESS=true` and deploy from the repository root. The homepage and OAuth consent page redirect to `/demo`. Sample edits stay in the current tab. The API reports `guest_only` at `/health` and returns HTTP 503 for workspace and MCP requests.

For a full deployment, configure the database, authentication and URLs below, then unset `NEXT_PUBLIC_GUEST_ONLY` and redeploy both services.

### 1. Put the schema on hosted Supabase

Vercel can't reach the local stack on your laptop. Create a project at
[supabase.com](https://supabase.com), then from the repo root:

```bash
supabase link --project-ref <your-project-ref>
supabase db push      # applies supabase/migrations/ — not the seed
```

For a new hosted project, the final migration creates a restricted
`task_api` database role with login disabled. Provision login for that
role with a unique generated password outside source control. Use the
transaction pooler host from **Connect → ORMs**, the URL-encoded password
and the project reference in the backend's sensitive `DATABASE_URL`:

```
postgresql+psycopg://task_api.YOUR_REF:YOUR_PASSWORD@YOUR_POOLER_HOST:6543/postgres?sslmode=require
```

Port `6543` is the transaction pooler. The backend detects that port and turns
off psycopg's prepared statements, which the pooler cannot support.

### 2. Deploy

Push to GitHub, import the repo in Vercel, and set the environment variables
from [`backend/.env.production.example`](backend/.env.production.example), plus
the frontend's `NEXT_PUBLIC_SUPABASE_URL` and
`NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`. They are baked in at build time, so
redeploy after changing them. In Supabase, set **Authentication → URL
Configuration → Site URL** to the deployed app's URL.

Before opening sign-up, keep email confirmation enabled in Supabase Auth
and set the backend's `BOOTSTRAP_ADMIN_EMAIL` to the owner's email.
If left blank, the first person to join becomes Admin. The setting has no
effect on existing members or invitations.

**`SERVERLESS=true` is required.** It changes two things that otherwise break:

- **No in-process connection pool.** Vercel runs many short-lived instances; if
  each holds a five-connection pool, Supabase runs out of connections. With it
  set, SQLAlchemy uses `NullPool` and lets the Supabase pooler do the pooling.
- **Stateless MCP transport.** The default transport keeps per-session state in
  memory and hands the client a session id. Across many instances, the next
  request may land somewhere that has never heard of that session. Stateless
  mode makes every request self-contained.

The cost of stateless mode is the server→client notification channel. None of
these tools use it, so nothing here is lost.

### 3. Turn off Deployment Protection

Vercel enables it on preview deployments, and on some plans production too. It
sits in front of every request, so Claude gets an auth wall instead of the MCP
handshake and the connector fails with no useful error. **Settings → Deployment
Protection**, disable it for production, or use a protection-bypass token.

### 4. Turn on Supabase's OAuth server

In the Supabase dashboard, **Authentication → OAuth Server**: enable it, allow
dynamic client registration, and set the authorization path to
`/oauth/consent` (these match `supabase/config.toml` for the local stack).
Set **Authentication → URL Configuration → Site URL** to the deployed app, so
the consent redirect lands on it.

### 5. Add the connector

**Settings → Connectors → Add custom connector**, then:

```
https://your-app.vercel.app/mcp
```

Check the endpoint first — without a token it should refuse you and say where
to sign in:

```bash
curl -si -X POST https://your-app.vercel.app/mcp | grep -i www-authenticate
# www-authenticate: Bearer resource_metadata="https://your-app.vercel.app/.well-known/oauth-protected-resource/mcp"
curl -s https://your-app.vercel.app/.well-known/oauth-protected-resource/mcp
```

Every tool call then runs as the Member who approved the connector. Someone
who can sign in but isn't a Member gets a readable refusal on each call.

### If you'd rather not use Vercel for the backend

The backend is an ordinary ASGI app, so any container host — Render, Railway,
Fly.io — runs it unchanged with `SERVERLESS` left off, which keeps the normal
connection pool and the stateful transport. Point the frontend at it with
`NEXT_PUBLIC_API_URL` and add that origin to `CORS_ORIGINS`. Worth it if you
later want SSE notifications or long-running work; unnecessary so far.

---

## MCP surface

**Tools**

| Tool | Purpose |
| --- | --- |
| `list_tasks` | Filter by Project, status, priority, Assignee, tag, due date; ranked free-text search |
| `get_task` | Fetch one by identifier (`WEB-42`), with its recent Activity and Comments |
| `create_task` | Add one to a Project, in any status; returns its identifier |
| `update_task` | Patch any subset of fields, including status and Assignees, or move it to another Project; `clear` empties a nullable one |
| `archive_task` / `unarchive_task` | Archive a task (the only way to get rid of one through Claude), or bring it back |
| `set_checklist` | Add, edit, check, uncheck, move or remove checklist items in one call, all or none |
| `promote_checklist_item` | Turn a checklist item into a Subtask |
| `add_dependency` / `remove_dependency` | Mark a task as blocked by another, or undo it; loops are refused |
| `add_comment` | Comment on a task as the connected Member, marked as through Claude |
| `edit_comment` | Change one of the connected Member's own Comments |
| `list_projects` | Every Project and its key |
| `create_project` | Create a Project |
| `list_members` | Active Members and their ids, to turn "Priya" into an Assignee |
| `my_tasks` | The connected Member's My tasks, from every Project, grouped Overdue / Today / Upcoming / No date |
| `task_stats` | For the workspace or one Project: counts by status and priority, per-Assignee load, done in the last 7 days, Blocked, top tags |

Every tool that takes a `task` accepts its Task identifier, an Identifier
alias, or its id. `create_task` and `update_task` also take a `parent`, for
Subtasks. Changing the Status of a Blocked task returns a `warning` naming its
blockers. Claude Mentions people with `@[Name](member id)`, using
`list_members`. There are deliberately no tools for permanent deletion,
Members, Invitations, roles, or re-keying and archiving Projects.

**Resources** — `tasks://mine` (the connected Member's My tasks, JSON) and `tasks://{identifier}`.

**Prompt** — `plan_my_day`, which has Claude read `my_tasks` and propose a
short plan for today, optionally around a focus you give it.

**Search** covers identifiers, titles, tags and descriptions, and orders by how
good the match is before the usual ordering applies:

| Rank | Match |
| --- | --- |
| 1 | The query is the task's identifier (`web-42` finds WEB-42) |
| 2 | Title is exactly the query |
| 3 | Title starts with it |
| 4 | Title contains it |
| 5 | A tag is exactly it |
| 6 | A tag contains it |
| 7 | Only the description mentions it |

So searching `demo` returns the task *called* "Demo" above one merely tagged
`#demo`, and both above one that mentions the word in passing. `%` and `_` are
escaped, so they match as literal characters rather than SQL wildcards. The web
UI and Claude share this — same `search` argument, same ranking.

Three details that matter more than they look:

- **Every response carries `today`.** Models are unreliable about the current
  date, and "due Friday" is unanswerable without it. Grounding it in the payload
  is cheaper than hoping.
- **`update_task` only sends fields that were supplied.** A partial update from
  Claude can't blank out a description it never mentioned. Because an omitted argument
  and an explicit `null` are indistinguishable by the time they arrive, erasing
  a field is a separate instruction: `clear=["due_date"]`. Naming a field in
  both places is rejected rather than guessed at.
- **Expected failures raise `ToolError`.** Anything else reaches the model as a
  bare `Error executing tool <name>` with no detail. An unknown task instead
  comes back as *"No task matches 'WEB-99'. Call `list_tasks` with `search` to
  find its identifier"*, and a stale Description edit tells Claude to call
  `get_task` and retry with the current version: errors Claude can recover from.

## Configuration

`backend/.env`:

| Variable | Default | Notes |
| --- | --- | --- |
| `DATABASE_URL` | local stack | `postgresql://` is rewritten to the async `postgresql+psycopg://` driver |
| `SUPABASE_URL` | local stack | Access tokens are checked against the signing keys this project publishes |
| `SUPABASE_JWT_SECRET` | *(blank)* | Only for projects still on the legacy shared JWT secret |
| `SUPABASE_SECRET_KEY` | *(blank)* | Secret key for broadcasting live updates; blank turns them off |
| `DB_ECHO` | `false` | Log every SQL statement |
| `SERVERLESS` | `false` | **Required on Vercel.** NullPool + stateless MCP |
| `CORS_ORIGINS` | `localhost:3000` | Comma-separated |
| `MCP_PATH` | `/mcp` | Connector endpoint path |
| `MCP_SERVER_NAME` | `task-manager` | The name the MCP server reports to Claude |
| `PUBLIC_URL` | *(from request)* | The app's public origin, used in the OAuth metadata; blank = forwarded Host header |
| `MCP_ALLOWED_HOSTS` | *(blank)* | Blank disables the Host-header check |

`frontend/.env.local`: `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`),
and `NEXT_PUBLIC_SUPABASE_URL` / `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` for
sign-in (from `supabase status` locally; Project Settings → API Keys when
hosted).

## How it was planned

The spec and the tickets it was built from are in
[`.scratch/task-management/`](.scratch/task-management).
