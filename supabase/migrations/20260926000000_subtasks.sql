-- Subtasks (see CONTEXT.md): a Task whose parent is another Task in the same
-- Project. One level only; the service keeps the rules about depth, Project,
-- completing and cancelling. Deleting a parent deletes its Subtasks.

alter table public.tasks
    add column parent_id uuid references public.tasks (id) on delete cascade,
    add constraint tasks_parent_not_self check (parent_id <> id);

create index tasks_parent_idx on public.tasks (parent_id) where parent_id is not null;
