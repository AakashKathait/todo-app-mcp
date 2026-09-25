-- Todo becomes Task and notes becomes Description (see CONTEXT.md).
-- Pure renames: no data is copied or rewritten.

alter type todo_status   rename to task_status;
alter type todo_priority rename to task_priority;

alter table public.todos rename to tasks;
alter table public.tasks rename column notes to description;

alter table public.tasks rename constraint todos_pkey          to tasks_pkey;
alter table public.tasks rename constraint todos_title_check   to tasks_title_check;

alter index public.todos_status_idx     rename to tasks_status_idx;
alter index public.todos_priority_idx   rename to tasks_priority_idx;
alter index public.todos_due_date_idx   rename to tasks_due_date_idx;
alter index public.todos_created_at_idx rename to tasks_created_at_idx;
alter index public.todos_tags_idx       rename to tasks_tags_idx;

alter function public.todos_touch_updated_at() rename to tasks_touch_updated_at;
alter trigger todos_touch_updated_at on public.tasks rename to tasks_touch_updated_at;
