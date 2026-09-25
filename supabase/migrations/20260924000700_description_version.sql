-- The Description conflict check: every change to a Task's Description moves
-- its version on, and an edit must name the version it was based on. An edit
-- based on an older version is refused, so nobody silently overwrites someone
-- else's Description work.

alter table public.tasks add column description_version integer not null default 0;
