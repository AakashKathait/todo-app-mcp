-- The full Task lifecycle and five Priorities (see CONTEXT.md: Status, Priority,
-- Closed). Enum values can't be reordered or removed in place, so both types
-- are rebuilt; every existing value carries over by name.

alter table public.tasks alter column status drop default;
alter table public.tasks alter column priority drop default;

alter type task_status rename to task_status_old;
create type task_status as enum ('backlog', 'todo', 'in_progress', 'in_review', 'done', 'cancelled');
alter table public.tasks alter column status type task_status using status::text::task_status;
drop type task_status_old;

alter type task_priority rename to task_priority_old;
create type task_priority as enum ('none', 'low', 'medium', 'high', 'urgent');
alter table public.tasks alter column priority type task_priority using priority::text::task_priority;
drop type task_priority_old;

alter table public.tasks alter column status set default 'todo';
-- None means nobody has triaged it yet.
alter table public.tasks alter column priority set default 'none';

alter table public.tasks add column cancelled_at timestamptz;

-- ---------------------------------------------------------------------------
-- Completed and cancelled times follow the Status on every write, whichever
-- route it came through: set on entering Done (or Cancelled), cleared on
-- leaving. A time the writer supplies on entry is kept, so the service's clock
-- wins over the database's.
-- ---------------------------------------------------------------------------
create or replace function public.tasks_touch_updated_at()
returns trigger
language plpgsql
as $$
begin
    if tg_op = 'UPDATE' then
        new.updated_at := now();
    end if;

    if new.status = 'done' then
        if tg_op = 'INSERT' or old.status is distinct from 'done' then
            new.completed_at := coalesce(new.completed_at, now());
        end if;
    else
        new.completed_at := null;
    end if;

    if new.status = 'cancelled' then
        if tg_op = 'INSERT' or old.status is distinct from 'cancelled' then
            new.cancelled_at := coalesce(new.cancelled_at, now());
        end if;
    else
        new.cancelled_at := null;
    end if;

    return new;
end;
$$;

drop trigger tasks_touch_updated_at on public.tasks;
create trigger tasks_touch_updated_at
    before insert or update on public.tasks
    for each row
    execute function public.tasks_touch_updated_at();
