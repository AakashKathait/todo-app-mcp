# 11: New Statuses and Priorities

**What to build:** Tasks use the full lifecycle: **Backlog, Todo, In progress, In review, Done, Cancelled**. Any Status can change to any other. Done sets the completion time, and leaving Done clears it. Cancelled records its own cancelled time and never counts as completed. **Priority** becomes None, Low, Medium, High or Urgent, and new Tasks default to None. The shared computed order is:
- Status: In review, In progress, Todo, Backlog, Done, Cancelled.
- Then Priority: Urgent, High, Medium, Low, None.
- Then soonest due date, with no date last.
- Then newest first.

The web app, REST and MCP all use the new values and order. Status and Priority changes are recorded in Activity.

**Blocked by:** 09 (Activity feed).

**Status:** ready-for-agent

- [x] All six Statuses and five Priorities are available in the web app, REST and MCP. New Tasks default to Priority None
- [x] The database keeps the completed and cancelled times correct on every Status change, whichever route the write came through
- [x] Cancelled Tasks are never counted as completed in stats
- [x] Lists follow the computed order above, with search rank first when searching
- [x] The web app's Open / Done filters are updated to match Open and Closed as the glossary defines them
- [x] Status and Priority changes appear in Activity
- [x] Service tests cover the timestamps for every transition into and out of Done and Cancelled, and the sort order
