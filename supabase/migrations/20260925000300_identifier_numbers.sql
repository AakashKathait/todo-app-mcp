-- Task numbers are never reused under a Project key: not after a Task is moved
-- or deleted, and not after its Project is deleted and the key taken again.
-- This keeps the highest number ever used under each key, so a new Project
-- with a used key carries on from there and an old link never lands on a
-- different Task.

create table public.identifier_numbers (
    workspace_id uuid    not null references public.workspaces (id),
    key          text    not null check (key ~ '^[A-Z]{2,5}$'),
    last_number  integer not null check (last_number > 0),
    primary key (workspace_id, key)
);

alter table public.identifier_numbers enable row level security;

-- What has been used so far: every Project's counter, and every Identifier alias.
insert into public.identifier_numbers (workspace_id, key, last_number)
select workspace_id, key, max(last_number)
from (
    select p.workspace_id, p.key, p.next_number - 1 as last_number
    from public.projects p
    where p.next_number > 1
    union all
    select p.workspace_id, a.key, a.number
    from public.identifier_aliases a
    join public.tasks t on t.id = a.task_id
    join public.projects p on p.id = t.project_id
) used
group by workspace_id, key;
