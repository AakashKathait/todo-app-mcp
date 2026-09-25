# 23: My tasks and plan my day

**What to build:** Each Member has a **My tasks** view: their Open, non-Archived Tasks and Subtasks across all Projects on which they're an Assignee. It is grouped into Overdue, Today, Upcoming and No date, using the Member's timezone. Tasks they created but aren't assigned to are not included. MCP gains `my_tasks`, which returns the same groups, and the `plan_my_day` prompt is rebuilt on top of My tasks. My tasks is the web app's default page after sign-in, and it updates live.

**Blocked by:** 13 (Multiple Assignees), 16 (Archiving and hard delete), 17 (Subtasks).

**Status:** ready-for-agent

- [x] My tasks includes exactly the Open, non-Archived Tasks and Subtasks the Member is assigned to, from every Project
- [x] Grouping into Overdue, Today, Upcoming and No date follows the Member's timezone
- [x] `my_tasks` returns the same content and grouping as the web view
- [x] `plan_my_day` uses `my_tasks` and still honours its optional focus
- [x] Tasks in an Archived Project are left out
- [x] Service tests use a fixed clock and two timezones to cover the grouping boundaries
