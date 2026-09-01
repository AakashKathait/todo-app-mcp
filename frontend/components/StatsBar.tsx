import type { TodoStats } from "@/lib/types";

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

export default function StatsBar({ stats }: { stats: TodoStats | null }) {
  if (!stats) {
    return <div className="h-[68px] rounded-xl border border-line bg-surface" />;
  }

  return (
    <div className="grid grid-cols-5 gap-2 rounded-xl border border-line bg-surface px-5 py-3">
      <Stat label="Open" value={stats.todo} />
      <Stat label="Active" value={stats.in_progress} />
      <Stat label="Done" value={stats.done} />
      <Stat label="Today" value={stats.due_today} />
      <Stat label="Overdue" value={stats.overdue} tone="warn" />
    </div>
  );
}
