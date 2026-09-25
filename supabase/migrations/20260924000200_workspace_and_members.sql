-- The Workspace (the team) and its Members. See CONTEXT.md and ADR 0001.

create type member_role as enum ('admin', 'member');

-- One Workspace per deployment for now. Everything that belongs to a team
-- carries a workspace_id anyway, so allowing more later is cheap.
create table public.workspaces (
    id         uuid primary key default gen_random_uuid(),
    created_at timestamptz not null default now()
);

-- A unique index on a constant allows exactly one row, which also makes two
-- simultaneous "first" sign-ups safe: the second insert fails.
create unique index workspaces_only_one on public.workspaces ((true));

create table public.members (
    id             uuid primary key default gen_random_uuid(),
    workspace_id   uuid        not null references public.workspaces (id),
    -- The Supabase Auth user. Deliberately no foreign key into auth.users:
    -- Members are never deleted, and the test database has no auth schema.
    auth_user_id   uuid        not null unique,
    email          text        not null,
    display_name   text        not null check (length(btrim(display_name)) > 0),
    role           member_role not null default 'member',
    -- An IANA name such as 'Asia/Kolkata'; "today" and Overdue are read in it.
    timezone       text        not null default 'UTC',
    created_at     timestamptz not null default now(),
    deactivated_at timestamptz
);

create index members_workspace_idx on public.members (workspace_id);

-- As with tasks: RLS on, no policies, so only the backend can read these.
alter table public.workspaces enable row level security;
alter table public.members    enable row level security;
