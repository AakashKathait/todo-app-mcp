"use client";

import { useState } from "react";
import { Icon, PriorityIcon, StatusIcon } from "./icons";
import { PRIORITIES, PRIORITY_LABELS, STATUS_LABELS, STATUSES } from "@/lib/labels";
import type { TaskStats } from "@/lib/types";

function Figure({ label, value, warn = false }: { label: string; value: number; warn?: boolean }) {
  return (
    <div className="flex min-w-24 flex-col gap-0.5 rounded-lg border border-line bg-surface px-3 py-2">
      <span className={`text-lg font-semibold tabular-nums ${warn && value > 0 ? "text-red-500" : "text-ink"}`}>{value}</span>
      <span className="text-[11px] text-ink-soft">{label}</span>
    </div>
  );
}

/** A row of small counts with a heading, e.g. every Status with its icon. */
function Breakdown({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <h3 className="text-[11px] font-medium text-ink-soft">{title}</h3>
      <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-ink">{children}</div>
    </div>
  );
}

/**
 * How the work is going, for the Workspace or one Project. The headline
 * numbers are always shown; the breakdowns open on request so they don't push
 * the Tasks down the page.
 */
export default function Insights({ stats, startOpen = false }: { stats: TaskStats | null; startOpen?: boolean }) {
  const [open, setOpen] = useState(startOpen);
  if (!stats) return <div className="h-16" aria-hidden />;
  const tags = Object.entries(stats.top_tags).slice(0, 6);

  return (
    <section className="flex flex-col gap-3" aria-label="Insights">
      <div className="flex flex-wrap items-stretch gap-2">
        <Figure label="Open" value={stats.open} />
        <Figure label="Due today" value={stats.due_today} />
        <Figure label="Overdue" value={stats.overdue} warn />
        <Figure label="Blocked" value={stats.blocked} warn />
        <Figure label="Done, last 7 days" value={stats.completed_last_7_days} />
        <button
          onClick={() => setOpen((shown) => !shown)}
          aria-expanded={open}
          className="ml-auto inline-flex items-center gap-1.5 self-center rounded-md px-2 py-1 text-xs text-ink-soft hover:bg-surface-muted hover:text-ink"
        >
          <Icon name="chart" className="size-3.5" />
          {open ? "Hide breakdown" : "Breakdown"}
        </button>
      </div>

      {open && (
        <div className="grid gap-4 rounded-lg border border-line bg-surface p-4 sm:grid-cols-2">
          <Breakdown title="By status">
            {STATUSES.map((status) => (
              <span key={status} className={`inline-flex items-center gap-1.5 ${stats.by_status[status] ? "" : "opacity-40"}`}>
                <StatusIcon status={status} />
                {STATUS_LABELS[status]} <span className="tabular-nums text-ink-soft">{stats.by_status[status]}</span>
              </span>
            ))}
          </Breakdown>
          <Breakdown title="By priority">
            {PRIORITIES.map((priority) => (
              <span key={priority} className={`inline-flex items-center gap-1.5 ${stats.by_priority[priority] ? "" : "opacity-40"}`}>
                <PriorityIcon priority={priority} />
                {PRIORITY_LABELS[priority]} <span className="tabular-nums text-ink-soft">{stats.by_priority[priority]}</span>
              </span>
            ))}
          </Breakdown>
          <Breakdown title="Open work by assignee">
            {stats.by_assignee.length === 0 && <span className="text-ink-soft">Nobody is assigned to open work.</span>}
            {stats.by_assignee.map(({ member, open: count, overdue }) => (
              <span key={member.id}>
                {member.display_name} <span className="tabular-nums text-ink-soft">{count}</span>
                {overdue > 0 && <span className="text-red-500"> · {overdue} overdue</span>}
              </span>
            ))}
          </Breakdown>
          <Breakdown title="Top tags">
            {tags.length === 0 && <span className="text-ink-soft">No tags yet.</span>}
            {tags.map(([tag, count]) => (
              <span key={tag} className="rounded-full border border-line px-2 py-0.5">
                {tag} <span className="tabular-nums text-ink-soft">{count}</span>
              </span>
            ))}
          </Breakdown>
        </div>
      )}
    </section>
  );
}
