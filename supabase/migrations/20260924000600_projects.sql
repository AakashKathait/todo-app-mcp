-- Projects (see CONTEXT.md: Project, Project key, Task identifier). Every Task
-- belongs to exactly one, and takes its number from the Project's counter, so
-- its Task identifier is KEY-n. Numbers are never reused.

create table public.projects (
    id           uuid primary key default gen_random_uuid(),
    workspace_id uuid        not null references public.workspaces (id),
    name         text        not null check (length(btrim(name)) > 0),
    description  text,
    key          text        not null check (key ~ '^[A-Z]{2,5}$'),
    -- The number the next Task created in (or moved into) this Project gets.
    next_number  integer     not null default 1 check (next_number > 0),
    created_at   timestamptz not null default now(),
    constraint projects_key_unique unique (workspace_id, key)
);

alter table public.projects enable row level security;

alter table public.tasks add column project_id uuid references public.projects (id);
alter table public.tasks add column number integer check (number > 0);

-- Tasks from before Projects existed go into a "General" Project, numbered
-- oldest first, so applying this to a database with data loses nothing.
-- (`supabase db reset` loads the seed after the migrations, so it skips this.)
do $$
declare
    workspace uuid;
    general   uuid;
    existing  integer;
begin
    select count(*) into existing from public.tasks;
    if existing = 0 then
        return;
    end if;

    select id into workspace from public.workspaces limit 1;
    if workspace is null then
        insert into public.workspaces default values returning id into workspace;
    end if;

    insert into public.projects (workspace_id, name, key, next_number)
    values (workspace, 'General', 'GEN', existing + 1)
    returning id into general;

    update public.tasks t
    set project_id = general, number = numbered.n
    from (select id, row_number() over (order by created_at, id) as n from public.tasks) numbered
    where t.id = numbered.id;
end;
$$;

alter table public.tasks alter column project_id set not null;
alter table public.tasks alter column number set not null;
alter table public.tasks add constraint tasks_project_number_unique unique (project_id, number);
