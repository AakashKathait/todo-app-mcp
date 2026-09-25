-- Dependencies (see CONTEXT.md): one Task is blocked by another, possibly in
-- another Project. Blocked is never stored: it is worked out from these rows
-- and the blockers' Status whenever a Task is read. The service refuses
-- cycles; a Task can't block itself.

create table public.dependencies (
    blocker_id uuid        not null references public.tasks (id) on delete cascade,
    blocked_id uuid        not null references public.tasks (id) on delete cascade,
    created_at timestamptz not null default now(),
    primary key (blocker_id, blocked_id),
    check (blocker_id <> blocked_id)
);

create index dependencies_blocked_idx on public.dependencies (blocked_id);

alter table public.dependencies enable row level security;
