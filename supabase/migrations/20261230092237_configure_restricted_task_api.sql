-- This app reads and writes through FastAPI. The browser only uses Supabase Auth.
-- Provision the task_api login and password separately in deployment secrets.
-- A local Supabase reset can preserve cluster roles, so reuse our app role.
do $$
begin
    if not exists (select from pg_roles where rolname = 'task_api') then
        create role task_api nologin nosuperuser nocreatedb nocreaterole noinherit nobypassrls;
    end if;
end $$;

grant usage on schema public to task_api;
do $$
declare
    tbl text;
begin
    foreach tbl in array array[
        'workspaces', 'members', 'invitations', 'activity', 'projects', 'tasks',
        'task_assignees', 'comments', 'identifier_aliases', 'notifications',
        'identifier_numbers', 'dependencies', 'checklist_items'
    ] loop
        execute format('revoke all privileges on table public.%I from anon, authenticated', tbl);
        execute format('grant select, insert, update, delete on table public.%I to task_api', tbl);
        execute format('create policy backend_access on public.%I for all to task_api using (true) with check (true)', tbl);
    end loop;
end $$;

alter function public.tasks_touch_updated_at() set search_path = pg_catalog, public;
revoke execute on function public.tasks_touch_updated_at() from public, anon, authenticated;
grant execute on function public.tasks_touch_updated_at() to task_api;
