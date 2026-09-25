# 10: Projects, keys and Task identifiers

**What to build:** Work is organised into **Projects**. Any Member can create a Project with a name, a Markdown description and a **Project key** (2–5 uppercase letters, unique in the Workspace), and everyone sees every Project. Every Task belongs to exactly one Project and gets a permanent **Task identifier**, `KEY-n`, from the Project's counter. Numbers are never reused. Creating a Task requires a Project: there is no default and no Inbox.

Anywhere a Task is expected, REST and MCP accept either its internal id or its Task identifier. Search ranks an exact Task identifier above every other match. The web app gets a Project list and a list view for each Project. MCP gains `list_projects` and `create_project`, and the instructions tell Claude to ask the Member which Project to use when it isn't clear.

**Blocked by:** 09 (Activity feed).

**Status:** ready-for-agent

- [x] Projects can be created and listed through the web app, REST and MCP. A duplicate or invalid key is refused with a clear message
- [x] Each new Task gets the next `KEY-n` in its Project, and numbers stay unique even when Tasks are created at the same moment
- [x] Creating a Task without a Project is refused on REST and MCP
- [x] A Task can be fetched and updated by its Task identifier through REST and every MCP tool that takes a Task
- [x] Searching `WEB-42` returns WEB-42 first
- [x] The web app shows the Projects and each Project's Task list
- [x] The seed data has a Project with Tasks
- [x] The service and MCP tests cover identifier resolution and the required-Project rule
