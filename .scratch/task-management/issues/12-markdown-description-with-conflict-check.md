# 12: Markdown Description with conflict check

**What to build:** A Task's **Description** is Markdown and is rendered in the web app. Two people must never lose Description work to each other. An update to the Description has to say which version of the Description it was based on. If someone else has changed it since, the update is refused as stale, and the error tells the client to read the Task again. Updates to other fields still apply only the fields supplied, and the last write wins for each field. Claude gets the same check through `update_task`, with a tool error it can act on. Description changes appear in Activity (merged per ticket 09).

**Blocked by:** 09 (Activity feed).

**Status:** ready-for-agent

- [x] The web app renders Markdown Descriptions safely, with no script injection, and edits them as Markdown
- [x] A Description update based on the current version succeeds and moves the version on
- [x] A Description update based on an older version is refused on REST and MCP, with a message saying to read the Task again
- [x] Updates that don't touch the Description are never refused as stale
- [x] The web editor handles a stale refusal by showing the newer Description instead of silently discarding either version
- [x] The service and MCP tests cover a successful edit, a stale edit, and the retry after reading the Task again
