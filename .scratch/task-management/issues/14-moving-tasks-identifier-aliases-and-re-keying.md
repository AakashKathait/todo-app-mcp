# 14: Moving Tasks, Identifier aliases and re-keying

**What to build:** A Member can move a Task to another Project. The Task takes the next number in the new Project, so WEB-42 might become MOB-17. Its old identifier becomes an **Identifier alias** that still resolves to the same Task everywhere: REST, every MCP tool, and search. Admins can rename a Project and change its Project key, and every Task in it gets an alias for its old identifier. Moves and key changes are recorded in Activity and never merge. Moving into an Archived Project is refused once ticket 16 exists. Carrying Subtasks along with a move comes in ticket 17.

**Blocked by:** 10 (Projects, keys and Task identifiers).

**Status:** ready-for-agent

- [x] Moving a Task gives it a new identifier in the destination Project, and the old identifier keeps resolving to it
- [x] Every Task identifier, current or alias, is unique
- [x] Admins can rename and re-key Projects. Members who aren't Admins can't, and no MCP tool can re-key
- [x] After a re-key, every old identifier in the Project still resolves
- [x] Searching an alias ranks the Task first
- [x] Moves appear in Activity as their own entries
- [x] The service and MCP tests cover moving, aliases after a move and after a re-key, and a chain of moves (an alias of an alias still resolves)
