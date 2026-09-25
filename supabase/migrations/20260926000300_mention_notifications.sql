-- Two more reasons to notify a Member: they were Mentioned in a Comment, or a
-- blocker of a Task they're assigned to became Closed or Archived.

alter type notification_kind add value 'mentioned';
alter type notification_kind add value 'blocker_resolved';
