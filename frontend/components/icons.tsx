import { PRIORITY_LABELS, STATUS_LABELS } from "@/lib/labels";
import type { TaskPriority, TaskStatus } from "@/lib/types";

/**
 * The same small icons everywhere a Status or Priority appears, so each can be
 * recognised at a glance: in lists, on Kanban cards, in menus and in the task panel.
 */

const STATUS_COLOR: Record<TaskStatus, string> = {
  backlog: "text-ink-soft",
  todo: "text-ink-soft",
  in_progress: "text-amber-500",
  in_review: "text-emerald-500",
  done: "text-accent",
  cancelled: "text-ink-soft",
};

// How much of the circle is filled, for the Statuses that are under way.
const PROGRESS: Partial<Record<TaskStatus, number>> = { in_progress: 0.5, in_review: 0.75 };

export function StatusIcon({ status, className = "" }: { status: TaskStatus; className?: string }) {
  const fill = PROGRESS[status];
  const pie = 2 * Math.PI * 2.5; // the inner circle's circumference
  return (
    <svg
      viewBox="0 0 14 14"
      className={`size-3.5 shrink-0 ${STATUS_COLOR[status]} ${className}`}
      role="img"
      aria-label={STATUS_LABELS[status]}
    >
      {status === "done" || status === "cancelled" ? (
        <>
          <circle cx="7" cy="7" r="6.25" fill="currentColor" />
          {status === "done" ? (
            <path d="M4.3 7.2 6.2 9l3.5-3.9" fill="none" stroke="white" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          ) : (
            <path d="m5 5 4 4M9 5 5 9" stroke="white" strokeWidth="1.4" strokeLinecap="round" />
          )}
        </>
      ) : (
        <>
          <circle
            cx="7"
            cy="7"
            r="6"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeDasharray={status === "backlog" ? "1.6 1.9" : undefined}
          />
          {fill !== undefined && (
            <circle
              cx="7"
              cy="7"
              r="2.5"
              fill="none"
              stroke="currentColor"
              strokeWidth="5"
              strokeDasharray={`${fill * pie} ${pie}`}
              transform="rotate(-90 7 7)"
            />
          )}
        </>
      )}
    </svg>
  );
}

export function PriorityIcon({ priority, className = "" }: { priority: TaskPriority; className?: string }) {
  const label = PRIORITY_LABELS[priority];
  if (priority === "urgent") {
    return (
      <svg viewBox="0 0 14 14" className={`size-3.5 shrink-0 text-orange-500 ${className}`} role="img" aria-label={label}>
        <rect x="1" y="1" width="12" height="12" rx="3" fill="currentColor" />
        <path d="M7 3.8v4" stroke="white" strokeWidth="1.6" strokeLinecap="round" />
        <circle cx="7" cy="10.1" r="0.95" fill="white" />
      </svg>
    );
  }
  if (priority === "none") {
    return (
      <svg viewBox="0 0 14 14" className={`size-3.5 shrink-0 text-ink-soft ${className}`} role="img" aria-label={label}>
        {[3, 7, 11].map((x) => (
          <rect key={x} x={x - 1} y="6.25" width="2" height="1.5" rx="0.5" fill="currentColor" />
        ))}
      </svg>
    );
  }
  const filled = { low: 1, medium: 2, high: 3 }[priority];
  return (
    <svg viewBox="0 0 14 14" className={`size-3.5 shrink-0 text-ink ${className}`} role="img" aria-label={label}>
      {[0, 1, 2].map((bar) => (
        <rect
          key={bar}
          x={1.5 + bar * 4}
          y={9 - bar * 3}
          width="3"
          height={4 + bar * 3}
          rx="1"
          fill="currentColor"
          opacity={bar < filled ? 1 : 0.25}
        />
      ))}
    </svg>
  );
}

/** Small line icons for navigation and actions: 16px, stroke follows the text colour. */
const PATHS = {
  copy: "M5.5 5.5h8v8h-8zM10.5 3V2h-8v8h1",
  check: "m3 8 3.2 3.2L13 4.5",
  inbox: "M2.5 9.5h3l1 1.5h3l1-1.5h3M3.5 3.5h9l1 6v3h-11v-3z",
  bell: "M8 2.5a3.5 3.5 0 0 0-3.5 3.5v2.5L3 11h10l-1.5-2.5V6A3.5 3.5 0 0 0 8 2.5zM6.5 13a1.5 1.5 0 0 0 3 0",
  folder: "M2 4.5A1.5 1.5 0 0 1 3.5 3h3l1.5 1.5h4.5A1.5 1.5 0 0 1 14 6v5.5a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 2 11.5z",
  plus: "M8 3.5v9M3.5 8h9",
  search: "M7 12a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM13.5 13.5 10.6 10.6",
  users: "M6 7.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM1.5 13.5c0-2.2 2-3.5 4.5-3.5s4.5 1.3 4.5 3.5M10.5 3a2.3 2.3 0 0 1 0 4.4M12 10.2c1.5.4 2.5 1.5 2.5 3.3",
  list: "M5.5 4h8M5.5 8h8M5.5 12h8M2.5 4h.01M2.5 8h.01M2.5 12h.01",
  kanban: "M2.5 2.5h3v11h-3zM6.5 2.5h3v7h-3zM10.5 2.5h3v9h-3z",
  gear: "M8 10a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM8 1.5v1.8M8 12.7v1.8M1.5 8h1.8M12.7 8h1.8M3.4 3.4l1.3 1.3M11.3 11.3l1.3 1.3M3.4 12.6l1.3-1.3M11.3 4.7l1.3-1.3",
  close: "M4 4l8 8M12 4l-8 8",
  archive: "M2.5 3.5h11v3h-11zM3.5 6.5v6h9v-6M6.5 9h3",
  trash: "M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.5 8.5h6l.5-8.5",
  menu: "M2.5 4h11M2.5 8h11M2.5 12h11",
  chevron: "M6 4l4 4-4 4",
  chart: "M3 13V8M7 13V4M11 13V9M2 13.5h12",
  logout: "M9.5 3.5h3v9h-3M6.5 5 3.5 8l3 3M3.5 8h7",
  user: "M8 7.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM3 13.5c0-2.5 2.2-4 5-4s5 1.5 5 4",
  link: "M6.5 9.5l3-3M7 4.5l1-1a2.8 2.8 0 0 1 4 4l-1 1M9 11.5l-1 1a2.8 2.8 0 0 1-4-4l1-1",
  calendar: "M3 4h10v9H3zM3 7h10M6 2.5v3M10 2.5v3",
  tag: "M2.5 8.5V3.5h5l6 6-5 5zM5.5 6h.01",
} as const;

export type IconName = keyof typeof PATHS;

export function Icon({ name, className = "" }: { name: IconName; className?: string }) {
  return (
    <svg
      viewBox="0 0 16 16"
      className={`size-4 shrink-0 ${className}`}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.4"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
