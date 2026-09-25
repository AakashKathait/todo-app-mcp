# 15: Comments

**What to build:** Members discuss work on the Task itself. Anyone can add a Markdown **Comment** to a Task. Only the author can edit or delete their own Comment. Edited Comments show an "edited" marker. Deleting a Comment erases its text and leaves a "Comment deleted" entry, so the conversation still makes sense. Comments appear in the Task's Activity, each marked with its Source, so a Comment Claude posts for a Member is visibly marked as coming from Claude. MCP gains `add_comment` and `edit_comment`. (Mentions come in ticket 21.)

**Blocked by:** 09 (Activity feed).

**Status:** ready-for-agent

- [x] Comments can be added through the web app, REST and MCP, and appear in Activity with Actor and Source
- [x] Only the author can edit or delete a Comment. Anyone else is refused, Admins included
- [x] An edited Comment shows an "edited" marker
- [x] A deleted Comment's text is gone, and a "Comment deleted" entry remains
- [x] The web app shows Comments in the Task's Activity with a way to add, edit and delete them
- [x] The service and MCP tests cover the authorship rules, editing, deleting, and the Source marking
