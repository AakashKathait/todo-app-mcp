# 21: Mentions and blocker-resolved Notifications

**What to build:** Members can **Mention** a teammate in a Comment, and the teammate is notified. Mentions are found in the Comment text, match active Members, and are shown as links to those Members in the web app. The web app suggests Members while typing a Mention. Claude can Mention people too, using the Members from `list_members`. Assignees of a Blocked Task are also notified when one of its blockers becomes Closed or Archived, so they know they can start. As with every Notification, the Actor is never notified about their own change.

**Blocked by:** 19 (Dependencies and Blocked), 20 (Notifications).

**Status:** ready-for-agent

- [x] A Mention of an active Member notifies them. Mentions of Deactivated or unknown Members notify nobody and don't cause an error
- [x] Editing a Comment to add a Mention notifies only the newly Mentioned Member
- [x] The web app suggests Members while typing a Mention and displays Mentions as links
- [x] A blocker becoming Done, Cancelled or Archived notifies the blocked Task's Assignees, except the Actor
- [x] The service and MCP tests cover Mentions (including through `add_comment`) and each blocker-resolved case
