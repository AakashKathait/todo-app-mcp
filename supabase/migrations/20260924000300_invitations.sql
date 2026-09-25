-- Invitations: after the first Admin, the only way to become a Member.

create type invitation_status as enum ('pending', 'accepted', 'revoked');

create table public.invitations (
    id           uuid primary key default gen_random_uuid(),
    workspace_id uuid              not null references public.workspaces (id),
    -- Stored lowercased; matched against the address a person signs in with.
    email        text              not null check (email = lower(email)),
    invited_by   uuid              not null references public.members (id),
    status       invitation_status not null default 'pending',
    created_at   timestamptz       not null default now(),
    decided_at   timestamptz
);

-- At most one pending Invitation per address; re-inviting reuses it.
create unique index invitations_one_pending_per_email
    on public.invitations (workspace_id, email) where status = 'pending';

alter table public.invitations enable row level security;
