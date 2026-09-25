# 22: Kanban board

**What to build:** Each Project has a **Kanban board**, with one column per Status in lifecycle order. Within each column, cards follow the shared computed order, and there is no manual ordering. Each card shows the Task identifier, title, Priority, Assignees, due date and Blocked marker. Dragging a card to another column changes its Status, following every existing rule. For example, dropping a parent with Open Subtasks into Done is refused, and the card goes back with the reason shown. The board takes the same filters as the list view and updates live.

**Blocked by:** 10 (Projects, keys and Task identifiers), 11 (New Statuses and Priorities).

**Status:** ready-for-agent

- [x] Each Project has a board with six Status columns, and Archived Tasks are hidden by default
- [x] Cards within a column follow the computed order
- [x] Dropping a card in another column changes its Status through the normal service path, so it's recorded in Activity and announced live
- [x] A refused drop puts the card back and shows the reason
- [x] The board updates live when others make changes
- [x] Switching between list view and board view keeps the current filters

## Comments

- The **Blocked marker** on cards waited for ticket 19 (Dependencies and Blocked) and was added with it.
- A refused drop already puts the card back and shows the service's reason. The example in "What to build" (a parent with Open Subtasks dropped into Done) becomes possible with ticket 17.
