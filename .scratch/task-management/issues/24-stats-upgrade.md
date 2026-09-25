# 24: Stats upgrade

**What to build:** Stats describe the team's work, not just raw counts. `task_stats` and the web app's stats bar can be scoped to the Workspace or to one Project. They report:
- Counts by Status and by Priority.
- Open and Overdue counts per Assignee.
- Tasks completed in the last seven days.
- The number of Blocked Tasks.
- Top Tags.

Cancelled Tasks never count as completed. Archived Tasks, and Tasks in Archived Projects, are left out. Overdue and "last seven days" use the viewer's timezone.

**Blocked by:** 13 (Multiple Assignees), 16 (Archiving and hard delete), 19 (Dependencies and Blocked).

**Status:** ready-for-agent

- [x] Stats accept an optional Project and return every measure listed, through the web app, REST and MCP
- [x] Cancelled is never counted as completed. Archived items are excluded
- [x] Open and Overdue per Assignee count a Task once for each of its Assignees
- [x] "Completed in the last seven days" and Overdue follow the viewer's timezone
- [x] The web app's stats bar shows the new measures, for the current Project when viewing one
- [x] Service tests use a fixed clock to cover each measure
