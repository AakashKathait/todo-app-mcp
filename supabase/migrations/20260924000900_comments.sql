-- Comments (see CONTEXT.md): Members discuss work on the Task itself. Each
-- Comment appears in the Task's Activity as one entry, with its Actor and
-- Source, so a Comment Claude posts for a Member is marked as such.

alter type activity_kind add value 'commented';

create table public.comments (
    id         uuid primary key default gen_random_uuid(),
    task_id    uuid          not null references public.tasks (id) on delete cascade,
    author_id  uuid          not null references public.members (id),
    source     change_source not null,
    -- Markdown. Erased when the Comment is deleted; the entry stays, so the
    -- conversation around it still makes sense.
    body       text check (length(btrim(body)) > 0),
    created_at timestamptz   not null default now(),
    edited_at  timestamptz,
    deleted_at timestamptz,
    check ((deleted_at is null) = (body is not null))
);

create index comments_task_idx on public.comments (task_id);

alter table public.comments enable row level security;

-- A new enum value can't be used in the transaction that adds it, so the
-- check compares the kind as text.
alter table public.activity
    add column comment_id uuid references public.comments (id) on delete cascade,
    add constraint activity_comment_check check ((kind::text = 'commented') = (comment_id is not null));
