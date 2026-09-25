# 18: Checklist items and Promote

**What to build:** A Task can have an ordered **Checklist** of small steps. Each item has text, a checked flag and a position. Members can add, edit, check, uncheck, reorder and remove items in the web app. Claude does all of these in one call with `set_checklist`. A Checklist item that turns out to be real work can be **Promoted**: the item is removed and a Subtask with the same text is created. Promoting is refused when the Task is itself a Subtask, because that would create a second level. Checklist changes are recorded in Activity and merged per ticket 09's rule.

**Blocked by:** 17 (Subtasks).

**Status:** ready-for-agent

- [x] Checklist items can be added, edited, checked, unchecked, reordered and removed through the web app and REST
- [x] `set_checklist` makes several changes in one call and applies them all or none
- [x] Order is kept, and reordering works predictably
- [x] Promoting creates a Subtask with the item's text and removes the item. Promoting on a Subtask is refused
- [x] Checklist changes appear in Activity, merged per the rule
- [x] The service and MCP tests cover ordering, all-or-none updates, and both Promote cases
