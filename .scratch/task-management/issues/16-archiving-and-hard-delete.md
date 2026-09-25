# 16: Archiving and hard delete

**What to build:** Things are **Archived**, not deleted. Any Member can archive or unarchive a Task (`archive_task` and `unarchive_task` in MCP). Only Admins can archive or unarchive a Project. Archived Tasks, and the Tasks of an Archived Project, disappear from normal views, search and stats, but a filter can show them. Tasks in an Archived Project are read-only, and creating or moving Tasks into one is refused. Admins can also delete a Task or Project permanently, from the web app only. This removes the Task or Project with everything attached, and its numbers are never reused. MCP has no way to delete permanently or to archive a Project. Archive and unarchive are recorded in Activity and never merge.

**Blocked by:** 10 (Projects, keys and Task identifiers).

**Status:** ready-for-agent

- [x] Any Member can archive or unarchive a Task through the web app, REST and MCP
- [x] Only Admins can archive or unarchive a Project, and only through the web app or REST, not MCP
- [x] Archived items are left out of default lists, search and stats, and an Archived filter shows them
- [x] Changes to Tasks in an Archived Project are refused, including creating Tasks in it or moving Tasks into it
- [x] Hard delete is available only to Admins, only in the web app, and removes everything attached to the Task or Project. Its numbers are never reused
- [x] Archive and unarchive appear in Activity
- [x] The service tests cover each permission, the read-only rule, and the default filters. The MCP tests confirm there are no hard-delete or Project-archive tools
