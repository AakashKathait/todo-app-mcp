# 19: Dependencies and Blocked

**What to build:** Members record that one Task is blocked by another, including across Projects, and can remove the link. A Task is **Blocked** while at least one of its blockers is Open and not Archived. Blocked is always derived and never stored, so it can't go out of step with the Dependencies. Self-dependencies and any Dependency that would create a cycle are refused. Changing the Status of a Blocked Task still succeeds, but the response carries a warning that names the Open blockers. The web app shows blockers, blocked Tasks and a Blocked marker. `get_task` returns the Dependencies and the Blocked flag. MCP gains `add_dependency` and `remove_dependency`. Adding and removing Dependencies is recorded in Activity.

**Blocked by:** 11 (New Statuses and Priorities), 16 (Archiving and hard delete).

**Status:** ready-for-agent

- [x] Dependencies can be added and removed through the web app, REST and MCP, including across Projects
- [x] Self-links and cycles of any length are refused with a readable message
- [x] Blocked is true only while at least one blocker is Open and not Archived. Done, Cancelled and Archived blockers don't block
- [x] Starting or finishing a Blocked Task succeeds with a warning naming the blockers, on both REST and MCP
- [x] The web app shows blockers and the Blocked marker. Lists can be filtered by Blocked
- [x] Dependency changes appear in Activity
- [x] Service tests cover cycle detection (direct and longer chains), derived Blocked in each blocker state, and the warning
