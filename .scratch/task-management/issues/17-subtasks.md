# 17: Subtasks

**What to build:** Big Tasks break into **Subtasks**. A Subtask is a full Task, with its own Status, Priority, Assignees and due date, whose parent is another Task. The rules:
- **Depth:** one level only. A Subtask can't have Subtasks.
- **Project:** a Subtask is always in its parent's Project.
- **Completing:** a parent can't become Done while any Subtask is Open. The error lists the Open Subtasks. Done and Cancelled both count as Closed.
- **Cancelling:** cancelling a parent also cancels its Open Subtasks, with one Activity entry per Task.
- **Done parents:** adding a Subtask to a Done parent, or reopening a Subtask of a Done parent, is refused with a message to reopen the parent first.
- **Moving:** moving a parent moves its Subtasks, and each gets a new identifier and alias (ticket 14). A Subtask can't be moved on its own.
- **Archiving:** archiving a parent archives its Subtasks.

The web app shows Subtasks in the Task detail. `get_task` returns them, and `update_task` can set a parent.

**Blocked by:** 11 (New Statuses and Priorities), 14 (Moving Tasks, Identifier aliases and re-keying), 16 (Archiving and hard delete).

**Status:** ready-for-agent

- [x] Subtasks can be created and listed through the web app, REST and MCP
- [x] A second level of nesting, or a parent in another Project, is refused
- [x] Every rule above is enforced in the service, with a readable message where a request is refused
- [x] Every cascaded change (cancel, move, archive) writes its own Activity entry on each Task it affects
- [x] The Task detail shows Subtasks with their Status and Assignees
- [x] Service tests cover each rule. The MCP tests check that the open-Subtasks refusal lists the identifiers
