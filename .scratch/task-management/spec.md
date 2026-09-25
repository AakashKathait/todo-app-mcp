# Spec: Turn the todo POC into a team task manager

Status: ready-for-agent

## Problem Statement

The app is a single-user todo list with no login. There is one shared list of Todos with a title, notes, three statuses, three priorities, a due date and tags. Anyone with the URL can read and change everything, and nothing records who changed what or whether the change came from the browser or from Claude.

A small team can't use it to run real work. They can't group work into Projects, assign it to people, break it into Subtasks, record what blocks what, or discuss it. They can't refer to a Task by a readable name, and they can't tell which changes Claude made for whom. Claude's connector is either wide open or protected by one shared secret, so it can't act as a particular Member. Deleting something loses it for good.

## Solution

A shared task manager for one Workspace (a small team), reachable from the web app and from Claude over MCP. Both front doors call the same service layer and behave identically.

Members sign in with Supabase Auth, and Claude connects through OAuth as a specific Member. Work is organised into Projects, each with a Project key, so every Task has a readable Task identifier such as `WEB-42`. A Task has a Markdown Description, a Status from a fixed lifecycle, a Priority, any number of Assignees, Tags, a due date, one level of Subtasks, a Checklist, and Dependencies on other Tasks.

Every change is recorded in the Task's Activity with its Actor and Source, alongside Comments with Mentions. Members get in-app Notifications when something needs their attention, and every open browser updates live. Things are Archived rather than deleted. Claude can do everyday work but can't delete permanently or manage people.

## User Stories

### Joining and signing in

1. As the first person to sign up, I want to become the Workspace's Admin automatically, so that someone can invite the rest of the team.
2. As an Admin, I want to send an Invitation by email, so that only people I choose can join.
3. As an Admin, I want to see pending Invitations and revoke them, so that a mistaken Invitation can't be used.
4. As an invited person, I want to accept an Invitation and sign in with Supabase Auth, so that I become a Member.
5. As someone without an Invitation, I want sign-up refused, so that a public URL doesn't let strangers in.
6. As an Admin, I want to promote a Member to Admin or demote an Admin to Member, so that responsibilities can be shared.
7. As an Admin, I want to deactivate someone who has left, so that they can no longer sign in.
8. As a Member, I want a Deactivated person's Comments and Activity to stay visible, marked "(deactivated)", so that the history has no gaps.
9. As a Member, I want a Deactivated person removed as Assignee from Open Tasks, with each removal in Activity, so that nothing looks owned by someone who has gone.
10. As a Member, I want to set my timezone, so that "today" and "overdue" match my calendar.
11. As a Member, I want to connect Claude to my account through OAuth, so that Claude acts as me and nobody else.
12. As a Member, I want an unauthenticated MCP request to be refused, so that the connector URL alone gives no access.

### Projects

13. As a Member, I want to see every Project in the Workspace, so that I have the full picture of the team's work.
14. As a Member, I want to create a Project with a name, a description and a Project key of 2–5 uppercase letters, so that its Tasks get readable identifiers.
15. As a Member, I want to be told if a Project key is already taken, so that identifiers never clash.
16. As a Member, I want Claude to create a Project for me ("set up a project for the Q4 launch"), so that I can start planning from chat.
17. As an Admin, I want to rename a Project or change its key, so that it stays accurate as the work changes.
18. As a Member, I want the old identifiers to keep resolving after a Project key change, so that links in Comments and chats keep working.
19. As an Admin, I want to archive a Project, so that finished work leaves the normal views without being lost.
20. As a Member, I want the Tasks of an Archived Project to be hidden and read-only, so that nobody keeps working on something the team has closed.
21. As an Admin, I want to unarchive a Project, so that a mistake can be undone.
22. As an Admin, I want to permanently delete a Project from the web app only, so that removing data for good is always a deliberate choice.

### Tasks

23. As a Member, I want to create a Task in a Project with a title, and optionally a Description, Status, Priority, Assignees, Tags and due date, so that work is recorded with the detail it needs.
24. As a Member, I want each new Task to get the next `KEY-n` identifier in its Project, so that I can refer to it easily.
25. As a Member, I want to write the Description in Markdown and see it rendered, so that I can use lists, links and code blocks.
26. As a Member, I want to change a Task's Status to any other Status, so that the tool never gets in the way of how the team works.
27. As a Member, I want to choose from Backlog, Todo, In progress, In review, Done and Cancelled, so that "won't do" is kept apart from "done".
28. As a Member, I want new Tasks to have Priority None, so that I can tell untriaged work from work deliberately rated Medium.
29. As a Member, I want to set Priority to Low, Medium, High or Urgent, so that the most urgent work stands out.
30. As a Member, I want to assign several Members to a Task, or none, so that shared or unowned work is shown accurately.
31. As a Member, I want to add and remove Tags, so that I can label work across Projects.
32. As a Member, I want to set or clear a due date, so that deadlines are visible.
33. As a Member, I want a Task's completion time set when it enters Done and cleared when it leaves, so that "completed" always means it's Done now.
34. As a Member, I want Cancelled Tasks to record when they were cancelled and never count as completed, so that stats stay honest.
35. As a Member, I want to move a Task to another Project, so that misfiled work can be fixed.
36. As a Member, I want a moved Task to get a new identifier in its new Project, with the old identifier still working as an Identifier alias, so that the prefix always shows where the Task lives.
37. As a Member, I want moving a parent Task to move its Subtasks with it, so that a Task and its Subtasks are never split across Projects.
38. As a Member, I want moving a Subtask on its own to be refused, so that the same-Project rule holds.
39. As a Member, I want to archive any Task, so that clutter can go without losing its history.
40. As a Member, I want archiving a parent to archive its Subtasks too, so that no Subtask is left without its parent.
41. As a Member, I want to unarchive a Task I could archive, so that a mistake can be undone.
42. As an Admin, I want to permanently delete a Task from the web app only, so that data is removed for good only on purpose.
43. As a Member, I want my Description edit rejected if someone else changed the Description after I loaded it, so that I never overwrite their work without knowing.
44. As a Member, I want edits to other fields to apply only to the fields I changed, so that two people editing different fields don't clash.

### Subtasks and Checklists

45. As a Member, I want to add Subtasks to a Task, each with its own Status, Assignees and due date, so that big work can be split into pieces that get assigned.
46. As a Member, I want adding a Subtask to a Subtask refused, so that the hierarchy stays one level deep.
47. As a Member, I want a Subtask always to be in its parent's Project, so that Project views are complete.
48. As a Member, I want marking a parent Done refused while any Subtask is Open, with an error listing the Open Subtasks, so that nothing is left unfinished without anyone noticing.
49. As a Member, I want Cancelled Subtasks to count as Closed, so that a parent can be Done when the remaining Subtasks were dropped.
50. As a Member, I want cancelling a parent to cancel its Open Subtasks too, with each change in its own Activity, so that "none of this is happening" applies to all of it.
51. As a Member, I want adding a Subtask to a Done parent refused, so that a finished Task doesn't quietly gain new work.
52. As a Member, I want reopening a Subtask of a Done parent refused with a message to reopen the parent first, so that a Done Task never has Open Subtasks.
53. As a Member, I want to add, edit, check, uncheck, reorder and remove Checklist items on a Task, so that I can track small steps in order.
54. As a Member, I want to Promote a Checklist item to a Subtask, so that a step that turns out to be real work can be assigned and tracked.

### Dependencies

55. As a Member, I want to mark a Task as blocked by another Task, including one in a different Project, so that the order of work is explicit.
56. As a Member, I want a Task to show as Blocked while any of its blockers is Open, so that I know it can't move yet.
57. As a Member, I want a Done, Cancelled or Archived blocker to stop blocking, so that Blocked always reflects real obstacles.
58. As a Member, I want a warning, not a refusal, when I start or finish a Blocked Task, so that the tool doesn't stop work that goes ahead anyway.
59. As a Member, I want a Dependency that would create a cycle refused, so that no group of Tasks can end up blocking each other forever.
60. As a Member, I want to remove a Dependency, so that outdated constraints go away.

### Activity and Comments

61. As a Member, I want each Task to show its Activity in time order (creation, field changes, Status changes, moves, archiving, Checklist changes, Comments), so that I can see what happened.
62. As a Member, I want each Activity entry to show its Actor and its Source (web or Claude), so that I know who made a change and whether Claude did it for them.
63. As a Member, I want quick successive edits to the same field by the same Actor and Source merged into one entry, so that Activity stays readable.
64. As a Member, I want Status, Assignee, Project and archive changes always to get their own entries, so that important events are never merged away.
65. As a Member, I want to comment on a Task, so that discussion stays with the work.
66. As a Member, I want to edit my own Comments, shown with an "edited" marker, so that I can fix mistakes openly.
67. As a Member, I want to delete my own Comments, leaving a "Comment deleted" entry, so that the conversation still makes sense afterwards.
68. As a Member, I want nobody else to be able to edit or delete my Comments, so that what I said stays mine.
69. As a Member, I want to Mention a teammate in a Comment, so that they're notified.
70. As a Member, I want Comments Claude posts for me to be marked with Source = Claude, so that readers know they were written by AI.

### Notifications and live updates

71. As a Member, I want a Notification when I'm made an Assignee, so that I know about new work.
72. As a Member, I want a Notification when I'm Mentioned, so that I see questions aimed at me.
73. As a Member, I want a Notification when someone comments on, or changes the Status of, a Task I'm assigned to, so that I stay up to date on my work.
74. As a Member, I want a Notification when a blocker of a Task I'm assigned to is resolved, so that I know I can start.
75. As a Member, I want no Notifications about my own changes, including ones Claude made for me, so that Notifications only contain things I didn't do.
76. As a Member, I want to see my Notifications and mark them read, so that I can work through them.
77. As a Member, I want every open browser to update within moments when anyone (or Claude) changes something, so that I never act on out-of-date information.

### Views, search and stats

78. As a Member, I want a list view of a Project's Tasks with filters for Status, Priority, Assignee, Tag, due date and Archived, so that I can find the work I care about.
79. As a Member, I want a Kanban board per Project with one column per Status, so that I can see the work at a glance.
80. As a Member, I want dragging a card to another column to change its Status, so that the board is a quick way to update work.
81. As a Member, I want a consistent computed order within lists and columns, so that the web app and Claude always see the same order.
82. As a Member, I want a My tasks view of my Open, non-Archived Tasks and Subtasks across all Projects, grouped Overdue / Today / Upcoming / No date in my timezone, so that I know what to do next.
83. As a Member, I want searching an exact Task identifier or Identifier alias to put that Task first, so that "WEB-42" finds WEB-42.
84. As a Member, I want search to keep ranking title matches above Tag matches above Description matches, so that the best results come first.
85. As a Member, I want stats for the Workspace or one Project (counts by Status and Priority, Open and Overdue per Assignee, completed in the last 7 days, and number Blocked), so that I can see how the work is going.

### Working through Claude

86. As a Member, I want to ask Claude to do any everyday Task, Comment, Checklist or Dependency action I can do in the web app, so that chat is a real second way in.
87. As a Member, I want Claude to accept Task identifiers and Identifier aliases, so that I can say "mark WEB-42 done".
88. As a Member, I want Claude to ask me which Project to use when I don't name one, so that Tasks don't end up in the wrong place.
89. As a Member, I want Claude's idea of "today" to be today in my timezone, so that "due tomorrow" means my tomorrow.
90. As a Member, I want Claude never to be able to delete anything permanently, manage people, or re-key or archive Projects, even when I'm an Admin, so that an AI with write access can't cause damage that can't be undone.
91. As a Member, I want Claude to get a clear, recoverable error when its Description edit is stale, so that it reads the Task again instead of overwriting.
92. As a Member, I want a "plan my day" prompt built on My tasks, so that Claude can help me prioritise.

## Implementation Decisions

### Architecture

- The **service layer remains the only place domain logic lives**. REST routes and MCP tools stay thin adapters that authenticate, turn the request into a service call, and map results and errors. Nothing implements a rule twice.
- Every service call takes a **context** with four parts:
  - **Actor**: the Member acting, or the Member Claude is connected as.
  - **Source**: web or Claude.
  - **Clock**: supplies "now", and "today" in the Actor's timezone.
  - **Publisher**: sends the change announcements.
  The service reads identity, time and outbound events only from the context, never from globals or the system clock.
- Domain errors are typed service exceptions: not found, not permitted, rule violated, stale Description, cycle. Each carries a readable message and any related Task identifiers. REST maps them to 4xx responses. MCP raises them as tool errors, worded so Claude knows what to do next.
- **Auth (ADR 0001):**
  - The web app uses Supabase Auth.
  - The REST API checks the Supabase JWT on every request.
  - The MCP server is an OAuth resource server that accepts the same Supabase-issued tokens.
  - Both adapters resolve the token to an active Member. No Member, or a Deactivated one, means refusal.
  - The POC's shared-secret bearer gate is removed.
- **Real-time (ADR 0002):**
  - After each committed write, the publisher sends a Supabase Realtime Broadcast event naming the affected Task and Project ids, with no content.
  - Browsers subscribe and refetch through the API.
  - The tables keep RLS enabled with no policies.
  - Polling is removed.
- **Migrations (ADR 0003):** the schema lives in Supabase CLI SQL migrations, starting from a clean baseline. SQLAlchemy models mirror it and never generate it. Local development uses the Supabase CLI local stack (Postgres, Auth, Realtime), which replaces the Docker Compose database.
- The existing POC data is thrown away. The new baseline has a small seed Project with Tasks.

### Renaming

- "Todo" becomes "Task" everywhere: tables, enums, models, schemas, service, REST routes, MCP tools, resources, prompt, frontend types and UI text.
- "Notes" becomes "Description".
- The app is renamed in the UI, README and MCP server name. The new display name is still to be decided, and the repo name is the owner's call.

### Schema (conceptual)

- **Workspace**: one row per deployment. Projects carry a Workspace reference from the start, so more Workspaces can be added later.
- **Member**:
  - Link to the Supabase Auth user, display name, email.
  - Role (Admin or Member), timezone, deactivated time.
- **Invitation**: email, inviting Admin, status (pending, accepted, revoked), created time.
- **Project**:
  - Workspace, name, Markdown description.
  - Project key: 2–5 uppercase letters, unique within the Workspace.
  - A next-number counter, archived time.
- **Task**:
  - Project, number within the Project, optional parent Task, title, Markdown Description.
  - Status and Priority.
  - Due date: a plain date with no time.
  - Tags (normalised to lowercase, trimmed, de-duplicated, as today).
  - Creator.
  - Completed time, cancelled time, archived time.
  - A Description version for the conflict check.
  - Created and updated times.
- **Task Assignee**: a Task–Member pair, unique.
- **Identifier alias**: a former Project key and number, pointing at a Task. The current identifier and every alias together are unique.
- **Checklist item**: Task, text, checked flag, position.
- **Dependency**: blocker Task and blocked Task, unique pair, never self-referencing.
- **Comment**: Task, author, Source, Markdown body, edited time, deleted time. The body is erased on delete.
- **Activity entry**:
  - Task, Actor, Source, kind.
  - The field affected, if any, with before and after values.
  - A link to a Comment, where relevant.
  - Created time and last-merged time.
- **Notification**: recipient, Task, kind, the Activity entry that triggered it, read time.
- **Enums**:
  - Status: backlog, todo, in_progress, in_review, done, cancelled.
  - Priority: none, low, medium, high, urgent.
  - Source: web, claude.
  - Role: admin, member.
- Completed and cancelled times are maintained on every Status change: set when entering the Status, cleared when leaving it. The rule is enforced in the database so that no write path can skip it, as the POC trigger does today.
- Task numbers come from the Project's counter, taken atomically, and are never reused.

### Domain rules (enforced in the service)

- **Permissions:**
  - Every Member can see every Project and every non-Archived Task.
  - Members can create and edit any Task, archive or unarchive any Task, and create Projects.
  - Only Admins can rename, re-key, archive, unarchive or delete Projects, delete Tasks, and manage Invitations, roles and deactivation.
  - The last active Admin can't be demoted or deactivated.
- **Tasks and Projects:**
  - Every Task belongs to exactly one Project.
  - Creating a Task requires a Project. There is no default Project and no Inbox.
  - Tasks in an Archived Project are read-only.
  - Creating a Task in, or moving a Task into, an Archived Project is refused.
- **Status:** any Status can change to any other. There is no workflow enforcement.
- **Subtasks:**
  - One level deep, in the same Project as the parent.
  - A parent can't become Done while any Subtask is Open. The error lists them.
  - Done and Cancelled both count as Closed.
  - Cancelling a parent cancels its Open Subtasks, with one Activity entry per Task.
  - Adding a Subtask to a Done parent, or reopening a Subtask of a Done parent, is refused.
- **Moving:**
  - Moving a parent moves its Subtasks. A Subtask can't be moved on its own.
  - Each moved Task takes the next number in the new Project, and its previous identifier becomes an Identifier alias.
  - Changing a Project key gives every Task in it an alias for its old identifier.
  - Moves are recorded in Activity.
- **Archiving:**
  - Archiving a parent archives its Subtasks.
  - Unarchiving can be done by whoever was allowed to archive.
  - Archived Tasks, and Tasks in Archived Projects, drop out of normal views, My tasks, stats and blocking.
- **Hard delete (Admin, web only):** removes the Task or Project together with its Subtasks, Checklist items, Comments, Activity, Dependencies, Notifications and aliases. Numbers are not reused.
- **Dependencies:**
  - Allowed across Projects. Self-dependencies and cycles are refused.
  - Blocked is derived, never stored: a Task is Blocked while at least one blocker is Open and not Archived.
  - Changing the Status of a Blocked Task succeeds, but the response includes a warning.
- **Checklist:**
  - Items keep a manual order.
  - Promoting an item removes it and creates a Subtask with the same text. This is refused if the Task is itself a Subtask, because that would break the one-level rule.
- **Assignees:** any number, all active Members. Deactivating a Member removes them from Open Tasks and records it in Activity.
- **Activity:**
  - Every change through the service writes an entry with its Actor and Source.
  - Consecutive changes to the same field by the same Actor and Source within about five minutes merge into one entry, keeping the first "before" and the latest "after".
  - Status, Assignee, Project and archive changes never merge.
  - Checklist changes merge under the same rule.
- **Comments:**
  - Only the author can edit or delete their own Comment.
  - An edit sets the edited time.
  - A delete erases the body and leaves a "Comment deleted" entry.
  - Mentions are parsed from the body, resolve to active Members, and trigger Notifications.
- **Notifications:**
  - Created when a Member is made an Assignee, is Mentioned, has a Task they're assigned to get a Comment or change Status, or has a blocker of a Task they're assigned to become Closed or Archived.
  - The Actor is never notified about their own change.
  - In-app only.
- **Conflicts:**
  - Updates apply only the fields supplied; the last write wins for each field.
  - A Description update must carry the Description version it was based on. A mismatch is refused as stale, and the error tells the client to read the Task again.
- **Time:**
  - "Today", Overdue and My tasks grouping use the viewing Member's timezone, from the context.
  - Due dates are plain dates.
- **Ordering** (the computed default for lists and Kanban columns, and what Claude sees):
  - Status: In review, In progress, Todo, Backlog, Done, Cancelled.
  - Then Priority: Urgent, High, Medium, Low, None.
  - Then due date, soonest first, with no date last.
  - Then newest first.
  - When searching, match rank comes before all of these.
- **Search:**
  - Rank 1: an exact Task identifier or Identifier alias.
  - Then the POC's ranking, with Description in place of notes: exact title, title prefix, title contains, exact Tag, Tag contains, Description.
  - LIKE wildcards stay escaped.
  - Comments are not searched.
- **Stats:**
  - Scope: the Workspace, or optionally one Project.
  - Counts by Status and by Priority.
  - Open and Overdue counts per Assignee.
  - Tasks completed in the last seven days.
  - Number of Blocked Tasks.
  - Top Tags.
  - Cancelled never counts as completed.

### REST API

- Resource-oriented endpoints: Members, Invitations, Projects, Tasks (with Subtasks), Checklist items, Dependencies, Comments, Activity, Notifications, My tasks, stats, and the current Member (me).
- Anywhere a Task is addressed, it can be given by its internal id, its Task identifier or an Identifier alias.
- Lists keep limit/offset pagination and the total-count header.
- Updates are partial. Clearing a nullable field is an explicit instruction, never inferred from a null.

### MCP surface

- **Tools:**
  - Tasks: `list_tasks`, `get_task`, `create_task`, `update_task`, `archive_task`, `unarchive_task`.
  - Comments: `add_comment`, `edit_comment`.
  - Checklist and Dependencies: `set_checklist`, `add_dependency`, `remove_dependency`.
  - Projects and Members: `list_projects`, `create_project`, `list_members`.
  - Overview: `my_tasks`, `task_stats`.
- **Prompt:** `plan_my_day`, built on My tasks.
- **Resources:** the current Member's open work, and a single Task by identifier.
- **What the bigger tools cover:**
  - `get_task` returns the Task with its Subtasks, Checklist, Dependencies, Blocked flag and recent Activity.
  - `update_task` covers fields, Assignees, Tags, Status, parent and moving to another Project.
  - `set_checklist` adds, edits, checks, reorders and removes Checklist items in one call.
- **Removed tools:**
  - `complete_todo` and `reopen_todo`, because the Status field in `update_task` covers them and Activity records the change the same way.
  - `delete_todo`.
- **Deliberately absent:** no tools for hard delete, membership, roles, Invitations, or re-keying or archiving Projects.
- Every tool that takes a Task accepts a Task identifier or Identifier alias.
- `create_task` requires a Project. The server instructions tell Claude to ask the Member when the Project isn't clear, never to guess.
- Every response includes `today` in the connected Member's timezone.
- The server instructions are rewritten to match. The reference to an activity log that doesn't exist goes, because Activity now does exist.

### Web app

- Sign-in and Invitation acceptance screens.
- Views:
  - A Project list.
  - Per-Project list and Kanban views.
  - A Task detail panel: Description, Subtasks, Checklist, Dependencies and Blocked state, Activity with Comments, Assignees.
  - My tasks.
  - Notifications.
  - Admin screens for Members and Invitations.
- Live updates via the Broadcast subscription. Changes arriving from elsewhere are highlighted, as the POC does today.
- Kanban drag-and-drop between columns changes Status. Order within a column is always computed.

### Delivery

Six vertical slices, each on its own branch and PR, each usable when it lands:

1. Rename to Task, plus Supabase Auth, Workspace, Members, Invitations, roles, timezone, deactivation and MCP OAuth.
2. Projects, Project keys, Task identifiers and Identifier aliases, the new Statuses and Priorities, and Description.
3. Activity (with Actor and Source), Comments and archiving.
4. Subtasks, Checklist items and Dependencies.
5. Notifications, Mentions and Realtime Broadcast (replacing polling).
6. List, Kanban and My tasks views, the stats upgrade, and the search update.

Auth comes first because every later slice needs an Actor. Activity comes before Subtasks and Dependencies so their cascades are recorded from the start.

## Testing Decisions

- **One seam: the service layer.** Tests call service functions with a context and assert only through the service's own reads: `get_task`, Activity, Notifications, My tasks, stats and search. They never query tables or inspect internals. A good test states a domain rule in domain language ("a parent with an Open Subtask can't become Done") and would survive any refactor that keeps the behaviour.
- **Context in tests:**
  - Fixture Members supply the Actor (Admin, Member, Deactivated).
  - Source is set explicitly.
  - A fixed clock gives an exact date, time and timezone, for Overdue, Today, My tasks grouping and the Activity merge window.
  - A recording publisher captures announced ids, so tests can assert that a write was announced without Realtime.
- **Database:**
  - Tests run against a dedicated `tasks_test` database from the Supabase local stack.
  - A guard refuses to run unless the database URL points at a test database.
  - Tables are reset between tests only inside that database.
- **Who runs them:** the project owner's global hook blocks the test runner from agent sessions to protect the dev database. The owner runs the tests, and agents write them and hand them over. The hook stays as it is.
- **What gets covered:** every rule under "Domain rules". In particular:
  - Permissions per role.
  - The Subtask depth, same-Project, completion and cancel-cascade rules.
  - Moves and key changes producing Identifier aliases.
  - Resolving identifiers and aliases.
  - Archive cascades, and the effect of archiving on blocking and views.
  - Cycle rejection and derived Blocked.
  - Checklist promotion.
  - Activity entries and the merge window.
  - Comment authorship rules.
  - Each Notification trigger, and that Actors never get their own.
  - The Description conflict check.
  - Timezone-dependent Today and Overdue.
  - Search ranking, including identifiers.
  - Stats, including that Cancelled isn't completed.
  - Publisher announcements on writes.
- **A thin MCP tool-level suite:** one test per tool, calling it the way a client would, with an authenticated context. It checks three things:
  - Arguments map correctly, including identifiers and aliases.
  - Domain errors come back as readable tool errors.
  - `today` is in the Member's timezone.
- **Not tested:** token verification internals, REST route wiring beyond what the MCP suite shows by analogy, and the UI.
- **Prior art:** the repo has no tests today. The POC's design notes (partial updates, the `clear` list, readable tool errors, `today` in every response) describe the behaviours the MCP suite should keep.

## Out of Scope

- Start dates, estimates, time tracking, recurring Tasks and file attachments (v2).
- Due-date reminder Notifications, which need a scheduled job (v2).
- Email or push Notifications. Notifications are in-app only.
- Watchers or followers.
- Custom Statuses or per-Project workflows.
- Per-Project access control or private Projects.
- More than one Workspace per deployment, and a Workspace switcher. Only the schema is ready for it.
- Open or domain-restricted sign-up.
- Manual ordering on Kanban or lists. Only Checklists have a manual order.
- Searching Comment text.
- Burndown charts and velocity.
- Migrating existing POC data.
- Renaming the repository.

## Further Notes

- **Still to decide:** the app's new display name, needed during slice 1.
- **Defaults this spec sets that weren't discussed explicitly.** Each is easy to change:
  - The Status and Priority order in the computed sort.
  - That the last active Admin can't be demoted or deactivated.
  - What hard delete removes.
  - That Task numbers are never reused.
  - That Tasks can't be created in, or moved into, an Archived Project.
  - That promoting a Checklist item on a Subtask is refused.
  - That Invitations can be revoked. Invitation expiry is not decided.
- Glossary: CONTEXT.md. Decisions: ADR 0001 (Supabase Auth with OAuth for MCP), ADR 0002 (Realtime via Broadcast from the service layer), ADR 0003 (Supabase CLI migrations, not Alembic).
