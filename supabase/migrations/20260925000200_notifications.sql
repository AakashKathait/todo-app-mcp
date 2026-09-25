-- Notifications (see CONTEXT.md): in-app alerts telling a Member that something
-- on a Task needs their attention. Each points at the Activity entry that
-- caused it. Nobody is notified about their own change.

create type notification_kind as enum ('assigned', 'commented', 'status_changed');

create table public.notifications (
    id           uuid primary key default gen_random_uuid(),
    recipient_id uuid              not null references public.members (id) on delete cascade,
    task_id      uuid              not null references public.tasks (id) on delete cascade,
    activity_id  uuid              not null references public.activity (id) on delete cascade,
    kind         notification_kind not null,
    created_at   timestamptz       not null default now(),
    read_at      timestamptz
);

create index notifications_recipient_idx on public.notifications (recipient_id, created_at desc);
create index notifications_unread_idx on public.notifications (recipient_id) where read_at is null;

alter table public.notifications enable row level security;
