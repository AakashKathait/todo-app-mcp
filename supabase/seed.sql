-- Demo data, loaded by `supabase db reset` after the migrations.
--
-- The Workspace exists before anyone joins; the first person to sign up still
-- becomes its Admin, because it has no Members yet.

insert into public.workspaces default values;

insert into public.projects (workspace_id, name, key, description, next_number)
select id, 'Getting started', 'START',
       'A few Tasks to try things out on. Rename or archive it once your own work is in.', 6
from public.workspaces;

insert into public.tasks (project_id, number, title, description, status, priority, due_date, tags)
select p.id, t.number, t.title, t.description, t.status::task_status, t.priority::task_priority, t.due_date, t.tags
from public.projects p,
     (values
        (1, 'Connect Claude',        'Add the connector in Claude and sign in with **your** account. See the README.', 'in_progress', 'high',   current_date,     array['setup','mcp']),
        (2, 'Invite the team',       'Members → invite by email. Invitees join with a sign-in link.',                  'todo',        'medium', current_date + 1, array['setup']),
        (3, 'Tidy the backlog',      null,                                                                             'backlog',     'none',   null,             array['admin']),
        (4, 'Review the first week', 'What worked, what didn''t.',                                                     'in_review',   'low',    current_date + 3, array['team']),
        (5, 'Read the MCP spec',     'Skim the transport section.',                                                    'done',        'none',   current_date - 2, array['reading'])
     ) as t(number, title, description, status, priority, due_date, tags)
where p.key = 'START';
