# 13: Multiple Assignees

**What to build:** A Task can have any number of **Assignees**, or none, chosen from active Members. People can add and remove Assignees in the web app and through `update_task`, and filter lists by Assignee. MCP gains `list_members`, so Claude can resolve "assign it to Priya". When a Member is deactivated (ticket 08), they are removed as Assignee from every Open Task, and each removal is recorded in that Task's Activity. Assignee changes are recorded in Activity and never merge.

**Blocked by:** 08 (Roles and deactivation), 09 (Activity feed).

**Status:** ready-for-agent

- [x] Assignees can be added and removed through the web app, REST and MCP. Assigning a Deactivated Member is refused
- [x] Lists can be filtered by Assignee on REST and MCP, and in the web app
- [x] `list_members` returns active Members with the details Claude needs to match names
- [x] Deactivating a Member removes them from Open Tasks only, with one Activity entry per Task, and leaves Closed Tasks unchanged
- [x] Assignee changes appear in Activity as their own entries
- [x] Service tests cover adding and removing Assignees, the deactivation cleanup, and the Assignee filter
