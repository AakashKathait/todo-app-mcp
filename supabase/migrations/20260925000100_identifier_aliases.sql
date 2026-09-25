-- Identifier aliases (see CONTEXT.md): a Task identifier a Task used to have,
-- left behind when the Task moved to another Project or its Project's key
-- changed. It keeps resolving to the same Task, so links in Comments and chats
-- keep working. An alias of an alias is just another row pointing at the Task.

create table public.identifier_aliases (
    key        text        not null check (key ~ '^[A-Z]{2,5}$'),
    number     integer     not null check (number > 0),
    task_id    uuid        not null references public.tasks (id) on delete cascade,
    created_at timestamptz not null default now(),
    -- An old identifier names exactly one Task. That it never equals a Task's
    -- current identifier is kept by the service (see service.py, re-keying).
    primary key (key, number)
);

create index identifier_aliases_task_idx on public.identifier_aliases (task_id);

alter table public.identifier_aliases enable row level security;
