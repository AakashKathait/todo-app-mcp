# 09: Activity feed

**What to build:** Every Task has an **Activity** feed, showing everything that happened to it in time order: creation and every field change, with before and after values. Each entry records its **Actor** and **Source**, so readers can see "Aakash via Claude changed Priority from Low to High". Consecutive changes to the same field by the same Actor and Source within about five minutes merge into one entry, keeping the first "before" and the latest "after". Status changes never merge. The web app shows the feed in the Task detail, and `get_task` returns the recent Activity.

From this ticket on, each ticket that adds a kind of change also records it here. That requirement is written into those tickets' acceptance criteria.

**Blocked by:** 04 (Sign-in, Workspace and Members).

**Status:** ready-for-agent

- [x] Creating a Task, and each field change through the service, writes an Activity entry with Actor, Source, field, before and after
- [x] Merging works as described, and never across different Actors, Sources or fields
- [x] Status changes always get their own entry
- [x] The Task detail in the web app shows the Activity, including each entry's Actor and Source
- [x] `get_task` includes recent Activity
- [x] Service tests use a fixed clock to check the merge window boundaries (just inside and just outside)
