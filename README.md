# Todo List App — MCP proof of concept

A todo list with two front doors onto the same data: a Next.js web UI, and an
MCP server that Claude connects to as a custom connector. Ask Claude to add,
re-prioritise or complete a todo in chat and watch the row light up in the
browser a second later.

```
                 ┌─────────────────┐
                 │  Next.js (3000) │  browser UI, polls every 3s
                 └────────┬────────┘
                          │ REST  /api/todos
                          ▼
     ┌────────────────────────────────────────┐
     │        FastAPI  (8000)                 │
     │  ┌──────────────┐   ┌───────────────┐  │
     │  │ REST router  │   │  MCP server   │  │  ← one process, one port
     │  └──────┬───────┘   └───────┬───────┘  │
     │         └────────┬──────────┘          │
     │            app/service.py              │  ← the only place logic lives
     └────────────────────┬───────────────────┘
                          │ SQLAlchemy (async, psycopg3)
                          ▼
              ┌───────────────────────┐
              │  Supabase PostgreSQL  │
              └───────────────────────┘
                          ▲
                          │  Streamable HTTP  /mcp
                 ┌────────┴────────┐
                 │     Claude      │  custom connector
                 └─────────────────┘
```

The MCP tools and the REST endpoints are both thin wrappers over
[`backend/app/service.py`](backend/app/service.py). There is no second
implementation to keep in sync, which is the main thing this POC is trying to
demonstrate.

## Layout

| Path | What it is |
| --- | --- |
| `db/schema.sql` | Tables, enums, indexes, the `updated_at` trigger, seed rows |
| `backend/app/service.py` | All todo logic — the shared core |
| `backend/app/routers/todos.py` | REST API for the web UI |
| `backend/app/mcp_server.py` | MCP tools, resources and a prompt |
| `backend/app/main.py` | FastAPI app; mounts the MCP endpoint at `/mcp` |
| `frontend/` | Next.js 16 App Router UI |
| `.mcp.json` | Project-scoped MCP config, picked up by Claude Code |

---

## 1. Database (Supabase)

1. Create a project at [supabase.com](https://supabase.com).
2. **SQL Editor → New query**, paste all of [`db/schema.sql`](db/schema.sql), run it.
   You should get one table, five seed rows, and a trigger.
3. **Connect → ORMs** (or Project Settings → Database) and copy the connection
   string. Use the **pooler** host, not the direct one.

Then change the scheme from `postgresql://` to `postgresql+psycopg://`:

```
postgresql+psycopg://postgres.abcdefgh:YOUR-PASSWORD@aws-0-us-east-1.pooler.supabase.com:6543/postgres
```

Port `6543` is the transaction pooler. The backend detects that port and turns
off psycopg's prepared statements, which the pooler cannot support.

> Prefer to work offline? `docker compose up -d`, load the schema with
> `docker compose exec -T db psql -U postgres postgres < db/schema.sql`, and
> point `DATABASE_URL` at `localhost:5432`.

RLS is enabled on `todos` with no policies, so the anon key can't read the
table. Everything goes through the backend — which means everything Claude does
goes through the same validation the web UI does.

## 2. Backend

```bash
cd backend
cp .env.example .env          # paste your DATABASE_URL into it
./run.sh                      # creates the venv, installs deps, starts uvicorn
```

Check it:

```bash
curl localhost:8000/health
# {"status":"ok","database":"up","mcp_endpoint":"/mcp","mcp_auth":"none"}
```

Interactive API docs are at <http://localhost:8000/docs>.

## 3. Frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
```

<http://localhost:3000>. The board polls every 3 seconds; anything that changed
since the last poll flashes, so writes coming from Claude are visible as they
land.

## 4. Connect Claude

### Claude Code (easiest, local, no tunnel)

[`.mcp.json`](.mcp.json) in the repo root already points at
`http://localhost:8000/mcp`. Start Claude Code in this directory, approve the
project MCP server when prompted, and `/mcp` will list `todo-list-app`.

### claude.ai / Claude Desktop custom connector

Custom connectors need a public **HTTPS** URL, so put a tunnel in front of the
backend:

```bash
cloudflared tunnel --url http://localhost:8000
# or: ngrok http 8000
```

Then in Claude: **Settings → Connectors → Add custom connector**, and paste the
tunnel URL with `/mcp` on the end:

```
https://your-tunnel-subdomain.trycloudflare.com/mcp
```

Claude will connect, run the MCP handshake, and show eight tools.

**About `MCP_API_TOKEN`.** The backend supports a bearer token on `/mcp`
([`BearerTokenGate`](backend/app/main.py)), and Claude Code can send one via a
`headers` entry in `.mcp.json`. The claude.ai custom-connector form, however,
only offers OAuth client credentials — there's no arbitrary-header field — so
for a web-Claude demo leave `MCP_API_TOKEN` blank and treat the tunnel as
short-lived and disposable. Anything longer than a demo wants real OAuth, which
the MCP SDK supports via `MCPServer(auth=...)`.

Set `MCP_ALLOWED_HOSTS` to your tunnel hostname once it stops changing; it turns
on the DNS-rebinding Host check, which is off by default so that a fresh tunnel
URL doesn't look like a broken connector.

## 5. Try it

With the UI open in one window and Claude in another:

- *"What's on my todo list?"*
- *"Add a high-priority todo to rehearse the demo, due Friday, tagged demo."*
- *"What's overdue?"*
- *"Mark the connector one as done."*
- *"Use the plan my day prompt."*

Each write should flash in the browser within about three seconds.

---

## Deploying

Both halves ship as one Vercel project using [Services](https://vercel.com/docs/services):
a Next.js service and a FastAPI service behind a single domain, wired up in
[`vercel.json`](vercel.json). One domain means the connector URL is just
`https://<your-app>.vercel.app/mcp`, and the browser calls `/api/todos`
same-origin with no CORS involved.

```
https://your-app.vercel.app
   ├── /mcp          ─┐
   ├── /api/*         ├─ service "api"  → backend/  (FastAPI + MCP)
   ├── /health        │
   └── /*            ─┴─ service "web"  → frontend/ (Next.js)
```

### 1. Move the database to Supabase

Vercel can't reach the Docker Postgres on your laptop. Run
[`db/schema.sql`](db/schema.sql) in the Supabase SQL Editor, then take the
connection string from **Connect → ORMs** — the pooler host on port 6543 — and
change `postgresql://` to `postgresql+psycopg://`.

### 2. Deploy

Push to GitHub, import the repo in Vercel, and set the environment variables
from [`backend/.env.production.example`](backend/.env.production.example).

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

### 4. Add the connector

**Settings → Connectors → Add custom connector**, then:

```
https://your-app.vercel.app/mcp
```

Confirm the endpoint first — this should list eight tools:

```bash
curl -sX POST https://your-app.vercel.app/mcp \
  -H 'content-type: application/json' \
  -H 'accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
```

### A word on auth

With `MCP_API_TOKEN` blank the endpoint is open: anyone with the URL can read
and write the todo list. That is a deliberate POC trade-off, because claude.ai's
connector form takes a URL and optional OAuth credentials — there is no field
for a bearer token. Options, in order of seriousness:

1. **Demo only, then delete.** Fine for showing the pattern to a team.
2. **Bearer token.** Set `MCP_API_TOKEN` and connect from Claude Code, which can
   send an `Authorization` header via `.mcp.json`.
3. **OAuth.** What a real deployment needs. The MCP SDK supports it through
   `MCPServer(auth=...)`, and it is the only option that ties a connector to a
   *user* — which is what you'd need before RLS could scope rows per person.

Don't put anything real in the todo list until option 3 is done.

### If you'd rather not use Vercel for the backend

The backend is an ordinary ASGI app, so any container host — Render, Railway,
Fly.io — runs it unchanged with `SERVERLESS` left off, which keeps the normal
connection pool and the stateful transport. Point the frontend at it with
`NEXT_PUBLIC_API_URL` and add that origin to `CORS_ORIGINS`. Worth it if you
later want SSE notifications or long-running work; unnecessary for this POC.

---

## MCP surface

**Tools**

| Tool | Purpose |
| --- | --- |
| `list_todos` | Filter by status, priority, tag, due date; ranked free-text search |
| `get_todo` | Fetch one by id |
| `create_todo` | Add one in any status; returns the new id |
| `update_todo` | Patch any subset of fields; `clear` empties a nullable one |
| `complete_todo` | Mark done |
| `reopen_todo` | Back to `todo` or `in_progress` |
| `delete_todo` | Permanent, flagged as such in its description |
| `todo_stats` | Counts by status, priority, tag; overdue and due-today |

**Resources** — `todos://open` (all unfinished, JSON) and `todos://{id}`.

**Prompt** — `plan_my_day`, which walks Claude through stats → open todos → a
short plan.

**Search** covers titles, tags and notes, and orders by how good the match is
before the usual ordering applies:

| Rank | Match |
| --- | --- |
| 1 | Title is exactly the query |
| 2 | Title starts with it |
| 3 | Title contains it |
| 4 | A tag is exactly it |
| 5 | A tag contains it |
| 6 | Only the notes mention it |

So searching `demo` returns the todo *called* "Demo" above one merely tagged
`#demo`, and both above one that mentions the word in passing. `%` and `_` are
escaped, so they match as literal characters rather than SQL wildcards. The web
UI and Claude share this — same `search` argument, same ranking.

Three details that matter more than they look:

- **Every response carries `today`.** Models are unreliable about the current
  date, and "due Friday" is unanswerable without it. Grounding it in the payload
  is cheaper than hoping.
- **`update_todo` only sends fields that were supplied.** A partial update from
  Claude can't blank out notes it never mentioned. Because an omitted argument
  and an explicit `null` are indistinguishable by the time they arrive, erasing
  a field is a separate instruction: `clear=["due_date"]`. Naming a field in
  both places is rejected rather than guessed at.
- **Expected failures raise `ToolError`.** Anything else reaches the model as a
  bare `Error executing tool <name>` with no detail. A missing id instead comes
  back as *"No todo has id … Call `list_todos` to get current ids"*, which
  Claude can actually recover from.

## Configuration

`backend/.env`:

| Variable | Default | Notes |
| --- | --- | --- |
| `DATABASE_URL` | localhost | Must use the `postgresql+psycopg://` scheme |
| `DB_ECHO` | `false` | Log every SQL statement |
| `SERVERLESS` | `false` | **Required on Vercel.** NullPool + stateless MCP |
| `CORS_ORIGINS` | `localhost:3000` | Comma-separated |
| `MCP_PATH` | `/mcp` | Connector endpoint path |
| `MCP_API_TOKEN` | *(blank)* | Blank = open endpoint; see the caveat above |
| `MCP_ALLOWED_HOSTS` | *(blank)* | Blank disables the Host-header check |

`frontend/.env.local`: `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`).

## What this POC leaves out

It is single-user and has no login — one shared todo list, and the MCP endpoint
is authenticated by a bearer token at best. Before this became anything real it
would need per-user auth carried through to the connector (OAuth, with the
token identifying a user and RLS policies scoping rows to them), the UI moved
from polling to Supabase Realtime, and an audit trail of which writes came from
Claude versus the browser.
# todo-app-mcp
