-- Archiving (see CONTEXT.md: Archived): the default way to get rid of a Task or
-- Project. Archived things leave normal views but keep their Activity and can
-- be brought back.

alter table public.tasks    add column archived_at timestamptz;
alter table public.projects add column archived_at timestamptz;

-- Hard delete (Admins, web only) removes a Project with everything in it. A
-- Task's Activity, Comments and Assignees already go with the Task.
alter table public.tasks drop constraint tasks_project_id_fkey;
alter table public.tasks
    add constraint tasks_project_id_fkey
    foreign key (project_id) references public.projects (id) on delete cascade;
