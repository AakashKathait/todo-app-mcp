# 08: Roles and deactivation

**What to build:** Admins manage the team from the web app. They can promote a Member to Admin, demote an Admin to Member, and deactivate someone who has left. A Deactivated Member can't sign in to the web app or through Claude. They still appear under their name, marked "(deactivated)", wherever they are referenced. The last active Admin can't be demoted or deactivated. None of this is available through MCP. (Removing Deactivated Members as Assignees comes in ticket 13.)

**Blocked by:** 04 (Sign-in, Workspace and Members).

**Status:** ready-for-agent

- [x] Admins can promote, demote and deactivate from a Members screen in the web app. Members who aren't Admins can't
- [x] Demoting or deactivating the last active Admin is refused with a clear message
- [x] A Deactivated Member's requests are refused on both REST and MCP
- [x] Deactivated Members are shown as "(deactivated)" wherever the web app lists Members
- [x] Service tests cover each role rule and the last-Admin rule
- [x] No MCP tool changes roles or deactivates anyone
