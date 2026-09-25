/** Today's date as YYYY-MM-DD in the given timezone (en-CA formats dates that way). */
function todayIn(timezone: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: timezone }).format(new Date());
}

/** "today", "in 3d", "2d overdue": counted in the viewing Member's timezone. */
export function DueLabel({ due, timezone }: { due: string; timezone: string }) {
  // Both are plain YYYY-MM-DD dates, so compare them as UTC midnights: no drift.
  const days = Math.round((Date.parse(due) - Date.parse(todayIn(timezone))) / 86_400_000);
  const label =
    days === 0 ? "today" : days === 1 ? "tomorrow" : days === -1 ? "yesterday" : days < 0 ? `${-days}d overdue` : `in ${days}d`;
  return (
    <span className={`text-[11px] ${days < 0 ? "font-medium text-red-500" : "text-ink-soft"}`} title={due}>
      {label}
    </span>
  );
}
