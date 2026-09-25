-- Assignees (see CONTEXT.md): any number of Members per Task, or none.

create table public.task_assignees (
    task_id   uuid not null references public.tasks (id) on delete cascade,
    member_id uuid not null references public.members (id),
    primary key (task_id, member_id)
);

-- For "whose work is this": the Assignee filter, My tasks, deactivation.
create index task_assignees_member_idx on public.task_assignees (member_id);

alter table public.task_assignees enable row level security;
