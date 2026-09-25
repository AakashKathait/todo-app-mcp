-- "Resolved" is a word CONTEXT.md keeps away from Closed: the Notification that
-- a blocker became Closed or Archived is "blocker cleared".

alter type notification_kind rename value 'blocker_resolved' to 'blocker_cleared';
