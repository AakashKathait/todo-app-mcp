import { PRIORITIES, PRIORITY_LABELS, STATUS_LABELS, STATUSES } from "@/lib/labels";
import type { TaskStats } from "@/lib/types";

function Stat({ label, value, tone }: { label: string; value: number; tone?: "warn" }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span
        className={`text-xl font-semibold tabular-nums ${
          tone === "warn" && value > 0 ? "text-red-500" : "text-ink"
        }`}
      >
        {value}
      </span>
      <span className="text-[11px] uppercase tracking-wide text-ink-soft">{label}</span>
    </div>
  );
}

/** One line of small labelled counts, e.g. every Status. */
function Counts({ title, entries }: { title: string; entries: [string, number][] }) {
  return (
    <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <span className="w-16 shrink-0 text-[10px] uppercase tracking-wide">{title}</span>
      {entries.map(([label, count]) => (
        <span key={label} className={count ? "" : "opacity-50"}>
          {label} <span className="tabular-nums text-ink">{count}</span>
        </span>
      ))}
    </div>
  );
}

/** How the work is going: for the Workspace, or the open Project. Archived work is left out. */
export default function StatsBar({ stats }: { stats: TaskStats | null }) {
  if (!stats) {
    return <div className="h-[68px] rounded-xl border border-line bg-surface" />;
  }

  const tags = Object.entries(stats.top_tags).slice(0, 5);

  return (
    <div className="flex flex-col gap-3 rounded-xl border border-line bg-surface px-5 py-3">
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-5">
        <Stat label="Open" value={stats.open} />
        <Stat label="Blocked" value={stats.blocked} tone="warn" />
        <Stat label="Due today" value={stats.due_today} />
        <Stat label="Overdue" value={stats.overdue} tone="warn" />
        <Stat label="Done, 7 days" value={stats.completed_last_7_days} />
      </div>

      <div className="flex flex-col gap-1.5 border-t border-line pt-2.5 text-[11px] text-ink-soft">
        <Counts title="Status" entries={STATUSES.map((status) => [STATUS_LABELS[status], stats.by_status[status]])} />
        <Counts title="Priority" entries={PRIORITIES.map((priority) => [PRIORITY_LABELS[priority], stats.by_priority[priority]])} />
        {stats.by_assignee.length > 0 && (
          <Counts
            title="Open by"
            entries={stats.by_assignee.map(({ member, open }) => [member.display_name, open])}
          />
        )}
        {stats.by_assignee.some(({ overdue }) => overdue > 0) && (
          <Counts
            title="Overdue"
            entries={stats.by_assignee.filter(({ overdue }) => overdue > 0).map(({ member, overdue }) => [member.display_name, overdue])}
          />
        )}
        {tags.length > 0 && <Counts title="Tags" entries={tags.map(([tag, count]) => [`#${tag}`, count])} />}
      </div>
    </div>
  );
}
