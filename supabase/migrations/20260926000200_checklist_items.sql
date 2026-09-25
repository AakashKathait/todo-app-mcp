-- Checklist items (see CONTEXT.md): tick-box steps inside a Task, in a manual
-- order. The service keeps positions 0..n-1 for each Task.

create table public.checklist_items (
    id         uuid primary key default gen_random_uuid(),
    task_id    uuid        not null references public.tasks (id) on delete cascade,
    text       text        not null check (length(btrim(text)) > 0),
    checked    boolean     not null default false,
    position   integer     not null check (position >= 0),
    created_at timestamptz not null default now()
);

create index checklist_items_task_idx on public.checklist_items (task_id, position);

alter table public.checklist_items enable row level security;
