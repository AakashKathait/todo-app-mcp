-- Baseline: the POC schema, unchanged, as the first Supabase CLI migration.
-- See docs/adr/0003-supabase-cli-migrations-not-alembic.md.
--
-- Seed rows live in supabase/seed.sql, which `supabase db reset` loads after
-- the migrations. They are not part of the schema.

-- ---------------------------------------------------------------------------
-- Enums
-- ---------------------------------------------------------------------------
create type todo_status as enum ('todo', 'in_progress', 'done');
create type todo_priority as enum ('low', 'medium', 'high');

-- ---------------------------------------------------------------------------
-- Table
-- ---------------------------------------------------------------------------
create table public.todos (
    id           uuid primary key default gen_random_uuid(),
    title        text          not null check (length(btrim(title)) > 0),
    notes        text,
    status       todo_status   not null default 'todo',
    priority     todo_priority not null default 'medium',
    due_date     date,
    tags         text[]        not null default '{}',
    created_at   timestamptz   not null default now(),
    updated_at   timestamptz   not null default now(),
    completed_at timestamptz
);

create index todos_status_idx     on public.todos (status);
create index todos_priority_idx   on public.todos (priority);
create index todos_due_date_idx   on public.todos (due_date);
create index todos_created_at_idx on public.todos (created_at desc);
create index todos_tags_idx       on public.todos using gin (tags);

-- ---------------------------------------------------------------------------
-- Keep updated_at / completed_at honest regardless of who writes (API or MCP)
-- ---------------------------------------------------------------------------
create function public.todos_touch_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at := now();

    if new.status = 'done' and (old.status is distinct from 'done') then
        new.completed_at := coalesce(new.completed_at, now());
    elsif new.status <> 'done' then
        new.completed_at := null;
    end if;

    return new;
end;
$$;

create trigger todos_touch_updated_at
    before update on public.todos
    for each row
    execute function public.todos_touch_updated_at();

-- ---------------------------------------------------------------------------
-- Row Level Security
--
-- The backend connects as the `postgres` role, which bypasses RLS. RLS is
-- enabled anyway, with no policies, so the anon / authenticated keys cannot
-- read the table directly: all access goes through the backend (and so
-- through the same service layer the MCP server uses).
-- ---------------------------------------------------------------------------
alter table public.todos enable row level security;
