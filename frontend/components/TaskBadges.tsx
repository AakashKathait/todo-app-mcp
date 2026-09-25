import { PRIORITY_LABELS, STATUS_LABELS } from "@/lib/labels";
import type { TaskPriority, TaskStatus } from "@/lib/types";

// No badge for None: untriaged is the quiet default.
const PRIORITY_STYLES: Record<Exclude<TaskPriority, "none">, string> = {
  urgent: "bg-red-500/20 text-red-700 dark:text-red-300",
  high: "bg-red-500/12 text-red-600 dark:text-red-400",
  medium: "bg-amber-500/12 text-amber-600 dark:text-amber-400",
  low: "bg-slate-500/12 text-ink-soft",
};

// Todo and Done speak for themselves in a list; the rest get a badge.
const STATUS_STYLES: Partial<Record<TaskStatus, string>> = {
  backlog: "bg-slate-500/12 text-ink-soft",
  in_progress: "bg-accent/12 text-accent",
  in_review: "bg-violet-500/12 text-violet-600 dark:text-violet-400",
  cancelled: "bg-slate-500/12 text-ink-soft",
};

const badge = "rounded px-1.5 py-0.5 text-[10px] font-medium uppercase";

export function PriorityBadge({ priority }: { priority: TaskPriority }) {
  if (priority === "none") return null;
  return <span className={`${badge} ${PRIORITY_STYLES[priority]}`}>{PRIORITY_LABELS[priority]}</span>;
}

export function StatusBadge({ status }: { status: TaskStatus }) {
  const style = STATUS_STYLES[status];
  return style ? <span className={`${badge} ${style}`}>{STATUS_LABELS[status]}</span> : null;
}

/** Shown while at least one blocker is Open; the title names them. */
export function BlockedBadge({ blockers }: { blockers: { identifier: string; blocks_now: boolean }[] }) {
  const open = blockers.filter((blocker) => blocker.blocks_now);
  return (
    <span
      className={`${badge} bg-orange-500/15 text-orange-700 dark:text-orange-300`}
      title={`Blocked by ${open.map((b) => b.identifier).join(", ")}`}
    >
      Blocked
    </span>
  );
}

const PROGRESS = {
  subtasks: { icon: "⤷", what: "subtasks closed" },
  checklist: { icon: "☑", what: "checklist items checked" },
};

/** "2/5": how much of a Task's Subtasks, or its Checklist, is finished. */
export function Progress({ kind, done, total }: { kind: keyof typeof PROGRESS; done: number; total: number }) {
  if (total === 0) return null;
  const { icon, what } = PROGRESS[kind];
  return (
    <span className="text-[11px] tabular-nums text-ink-soft" title={`${done} of ${total} ${what}`}>
      {icon} {done}/{total}
    </span>
  );
}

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
