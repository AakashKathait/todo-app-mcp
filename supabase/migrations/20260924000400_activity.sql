-- Activity: everything that happened to a Task, with its Actor and Source.

create type change_source as enum ('web', 'claude');
create type activity_kind as enum ('created', 'changed');

create table public.activity (
    id             uuid primary key default gen_random_uuid(),
    -- Recording order. Timestamps can tie (one update changing several fields).
    seq            bigint generated always as identity,
    task_id        uuid          not null references public.tasks (id) on delete cascade,
    actor_id       uuid          not null references public.members (id),
    source         change_source not null,
    kind           activity_kind not null,
    -- For 'changed': which field, and its value before and after (as JSON).
    field          text,
    before         jsonb,
    after          jsonb,
    created_at     timestamptz   not null default now(),
    -- Quick successive edits are merged into one entry; this is the latest.
    last_merged_at timestamptz   not null default now(),
    check ((kind = 'changed') = (field is not null))
);

create index activity_task_idx on public.activity (task_id, seq desc);

alter table public.activity enable row level security;
