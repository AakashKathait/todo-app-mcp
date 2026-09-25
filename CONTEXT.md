# Task Management

A shared task manager for a small team, reachable both from the web app and from Claude over MCP, with both front doors driving the same behaviour.

## Language

### People

**Workspace**:
The team: the single top-level boundary that owns every Project and Member.
_Avoid_: Organisation, team, account, tenant

**Member**:
A person who belongs to the Workspace and can see every Project in it.
_Avoid_: User, account, teammate

**Admin**:
A Member who can also manage membership and archive or delete Projects; the first person to sign up becomes one.
_Avoid_: Owner, manager, superuser

**Deactivated**:
A former Member who can no longer sign in, but whose Comments and Activity remain under their name.
_Avoid_: Deleted, removed, suspended

**Invitation**:
An Admin's offer, sent by email, for someone to join the Workspace; the only way to become a Member.
_Avoid_: Sign-up, request, join link

### Work

**Project**:
The container every Task belongs to; a Task cannot exist outside one.
_Avoid_: List, board, folder, inbox

**Project key**:
A short uppercase code (2–5 letters) that prefixes the Task identifiers of a Project, e.g. `WEB`.
_Avoid_: Prefix, code, slug

**Task identifier**:
A Task's human-readable name in the form `KEY-n`, e.g. `WEB-42`, used by people and Claude to refer to it; its prefix always matches the Task's current Project.
_Avoid_: Ticket number, task id, reference

**Identifier alias**:
A former Task identifier, left behind by a move or a Project key change, that still resolves to the same Task.
_Avoid_: Redirect, old id, legacy id

**Task**:
A unit of work with a Status, belonging to exactly one Project.
_Avoid_: Todo, item, ticket, issue

**Description**:
The Markdown body of a Task, holding its detail.
_Avoid_: Notes, body, details

**Priority**:
How urgent a Task is: None, Low, Medium, High or Urgent. None means nobody has triaged it yet.
_Avoid_: Importance, severity

**Subtask**:
A Task whose parent is another Task in the same Project; Subtasks cannot have Subtasks of their own.
_Avoid_: Child task, sub-item

**Checklist item**:
A tick-box step inside a Task, with no Status of its own beyond checked or unchecked.
_Avoid_: Subtask, step, todo

**Promote**:
To turn a Checklist item into a Subtask of the same Task when it turns out to be real work.
_Avoid_: Convert, upgrade

**Assignee**:
A Member responsible for a Task; a Task may have several or none.
_Avoid_: Owner, responsible, user

**Status**:
Where a Task is in its lifecycle: one of Backlog, Todo, In progress, In review, Done or Cancelled.
_Avoid_: State, stage, column

**Done**:
The Status of a Task whose work was completed.
_Avoid_: Complete, closed, finished

**Cancelled**:
The Status of a Task that will not be done; distinct from Done and never counted as completed work.
_Avoid_: Won't do, rejected

**Closed**:
A Task whose Status is Done or Cancelled.
_Avoid_: Finished, resolved

**Open**:
A Task that is not Closed.
_Avoid_: Active, pending, unfinished

**Dependency**:
A relationship in which one Task is blocked by another, possibly in a different Project.
_Avoid_: Link, relation, prerequisite

**Blocked**:
A Task with at least one Open blocker. Being Blocked is derived from its Dependencies and is not a Status.
_Avoid_: Waiting, on hold, stuck

**My tasks**:
A Member's Open, non-Archived Tasks and Subtasks on which they are an Assignee, across all Projects.
_Avoid_: My work, assigned to me, inbox

**Tag**:
A free-form label on a Task that cuts across Projects.
_Avoid_: Label, category

**Archived**:
Hidden from normal views but recoverable, with its Activity intact; the default way to get rid of a Task or Project.
_Avoid_: Deleted, trashed, removed

### History and communication

**Activity**:
The chronological record of everything that happened to a Task: creation, field changes, Status changes and Comments.
_Avoid_: Audit log, history, changelog

**Comment**:
A Member's message on a Task, shown in its Activity.
_Avoid_: Note, reply, message

**Mention**:
A reference to a Member inside a Comment that notifies them.
_Avoid_: Tag, ping

**Notification**:
An in-app alert telling a Member that something on a Task needs their attention.
_Avoid_: Alert, message, inbox item

**Actor**:
The Member on whose behalf a change was made; when Claude acts, the Actor is the Member it is connected as.
_Avoid_: User, author

**Source**:
The front door a change came through: the web app or Claude.
_Avoid_: Channel, client, origin
