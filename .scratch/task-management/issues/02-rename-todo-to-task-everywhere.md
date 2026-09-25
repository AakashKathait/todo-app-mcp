# 02: Rename Todo to Task everywhere

**What to build:** The app speaks the glossary's language. Todo becomes **Task** and notes becomes **Description**, everywhere: tables, enums, models, schemas, service, REST routes, MCP tools, resources, prompt, frontend types and UI text. The MCP tools become `list_tasks`, `get_task`, `create_task`, `update_task` and `task_stats`. `complete_todo`, `reopen_todo` and `delete_todo` are removed, because Status in `update_task` covers the first two and archiving (ticket 16) replaces deletion. The MCP server instructions are rewritten to match, and the reference to an activity log that doesn't exist yet is removed. Apart from the rename and the removed tools, behaviour is unchanged.

Existing data is thrown away (spec decision), so this is a new baseline migration, not a data migration. The codebase is small enough for the rename to land as one change.

**Blocked by:** 01 (Local Supabase stack and migration baseline).

**Status:** ready-for-agent

- [x] No "todo" or "notes" remains as a domain term in the schema, API, MCP surface, types or UI text (the Todo *Status* value is still allowed)
- [x] REST and MCP both expose Tasks with a Description field, and search ranks Description where it used to rank notes
- [x] The MCP tool list matches the renamed set, and the complete, reopen and delete tools are gone
- [x] The MCP instructions describe only behaviour that exists
- [x] The web app works end to end with the renamed API
