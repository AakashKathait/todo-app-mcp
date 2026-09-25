# 20: Notifications

**What to build:** Members get in-app **Notifications** when something needs their attention:
- They are made an Assignee.
- Someone comments on a Task they're assigned to.
- A Task they're assigned to changes Status.

Nobody is ever notified about their own change, including a change Claude made for them. The web app shows a Notifications list with an unread count, and Members can mark Notifications read. Each Notification links to its Task and to the Activity entry that caused it. Live updates (ticket 05) keep the unread count current. (Mentions and blocker-resolved Notifications come in ticket 21.)

**Blocked by:** 13 (Multiple Assignees), 15 (Comments).

**Status:** ready-for-agent

- [x] Each of the three triggers notifies every relevant Assignee except the Actor
- [x] A change made through Claude on a Member's behalf doesn't notify that Member
- [x] Notifications can be listed and marked read through the web app and REST
- [x] The web app shows an unread count that updates live
- [x] Deactivated Members receive no Notifications
- [x] Service tests cover each trigger and the rule that the Actor is never notified
