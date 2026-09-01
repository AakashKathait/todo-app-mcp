-- Todo List App — Supabase / PostgreSQL schema
-- Run this in the Supabase SQL Editor (Dashboard -> SQL Editor -> New query).

create extension if not exists "pgcrypto";

-- ---------------------------------------------------------------------------
-- Enums
-- ---------------------------------------------------------------------------
do $$
begin
  if not exists (select 1 from pg_type where typname = 'todo_status') then
    create type todo_status as enum ('todo', 'in_progress', 'done');
  end if;
  if not exists (select 1 from pg_type where typname = 'todo_priority') then
    create type todo_priority as enum ('low', 'medium', 'high');
  end if;
end$$;

-- ---------------------------------------------------------------------------
-- Table
-- ---------------------------------------------------------------------------
create table if not exists public.todos (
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

create index if not exists todos_status_idx     on public.todos (status);
create index if not exists todos_priority_idx   on public.todos (priority);
create index if not exists todos_due_date_idx   on public.todos (due_date);
create index if not exists todos_created_at_idx on public.todos (created_at desc);
create index if not exists todos_tags_idx       on public.todos using gin (tags);

-- ---------------------------------------------------------------------------
-- Keep updated_at / completed_at honest regardless of who writes (API or MCP)
-- ---------------------------------------------------------------------------
create or replace function public.todos_touch_updated_at()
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

drop trigger if exists todos_touch_updated_at on public.todos;
create trigger todos_touch_updated_at
    before update on public.todos
    for each row
    execute function public.todos_touch_updated_at();

-- ---------------------------------------------------------------------------
-- Row Level Security
--
-- This POC connects as the `postgres` role over the Supabase connection
-- pooler, which BYPASSES RLS. RLS is enabled here anyway so that the anon /
-- authenticated keys cannot read the table directly -- all access is forced
-- through the FastAPI backend (and therefore through the MCP server).
-- ---------------------------------------------------------------------------
alter table public.todos enable row level security;

-- No permissive policies are defined on purpose: anon/authenticated get nothing.

-- ---------------------------------------------------------------------------
-- Seed data (safe to re-run: only seeds an empty table)
-- ---------------------------------------------------------------------------
insert into public.todos (title, notes, status, priority, due_date, tags)
select * from (values
    ('Wire up the MCP connector', 'Point Claude at the /mcp endpoint and confirm the tools list.', 'in_progress'::todo_status, 'high'::todo_priority,   current_date,               array['poc','mcp']),
    ('Draft the demo script',     'Two minutes: create, list, complete, all from chat.',              'todo'::todo_status,        'medium'::todo_priority, current_date + 1,           array['demo']),
    ('Buy oat milk',              null,                                                               'todo'::todo_status,        'low'::todo_priority,    null,                       array['errands']),
    ('Deploy the backend',        'Tunnel first, real host later.',                                   'todo'::todo_status,        'high'::todo_priority,   current_date + 3,           array['poc','infra']),
    ('Read the MCP spec',         'Skim the transport section.',                                      'done'::todo_status,        'medium'::todo_priority, current_date - 2,           array['reading'])
) as seed(title, notes, status, priority, due_date, tags)
where not exists (select 1 from public.todos);
