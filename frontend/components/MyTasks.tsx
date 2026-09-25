"use client";

import { useCallback, useEffect, useState } from "react";
import { BlockedBadge, DueLabel, PriorityBadge, StatusBadge } from "./TaskBadges";
import { api, ApiError } from "@/lib/api";
import { subscribeToChanges } from "@/lib/live";
import { navigate } from "@/lib/route";
import type { Member, MyTasks as MyTasksData, Task } from "@/lib/types";

const GROUPS: { key: keyof Omit<MyTasksData, "today">; label: string; empty: string }[] = [
  { key: "overdue", label: "Overdue", empty: "Nothing overdue." },
  { key: "due_today", label: "Today", empty: "Nothing due today." },
  { key: "upcoming", label: "Upcoming", empty: "Nothing with a later due date." },
  { key: "no_date", label: "No date", empty: "Nothing undated." },
];

/** One Task: opening it goes to its Project, where it can be changed. */
function Row({ task, timezone }: { task: Task; timezone: string }) {
  return (
    <li className="flex items-center gap-3 rounded-lg border border-line bg-surface px-3 py-2">
      <button
        onClick={() => navigate({ project: task.project_key, task: task.identifier })}
        className="flex min-w-0 flex-1 items-center gap-2 text-left"
        title="Open in its Project"
      >
        <span className="shrink-0 font-mono text-[11px] text-ink-soft">{task.identifier}</span>
        <span className="truncate text-sm text-ink hover:underline">{task.title}</span>
        {task.parent && <span className="shrink-0 text-[11px] text-ink-soft">in {task.parent.identifier}</span>}
      </button>
      <span className="flex shrink-0 items-center gap-1.5">
        <PriorityBadge priority={task.priority} />
        <StatusBadge status={task.status} />
        {task.blocked && <BlockedBadge blockers={task.blockers} />}
        {task.due_date && <DueLabel due={task.due_date} timezone={timezone} />}
      </span>
    </li>
  );
}

/**
 * My tasks, the home page: the signed-in Member's Open, non-Archived Tasks and
 * Subtasks from every Project, grouped by due date in their timezone. A read-only
 * view: each Task opens in its Project. It refetches whenever anything changes,
 * here, elsewhere or through Claude.
 */
export default function MyTasks({ me }: { me: Member }) {
  const [mine, setMine] = useState<MyTasksData | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setMine(await api.myTasks());
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't load your tasks.");
    }
  }, []);

  useEffect(() => {
    void load();
    return subscribeToChanges(() => void load());
  }, [load]);

  const count = mine ? GROUPS.reduce((sum, group) => sum + mine[group.key].length, 0) : 0;

  return (
    <div className="flex flex-col gap-4">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">My tasks</h1>
        <p className="mt-0.5 text-xs text-ink-soft">
          Every Open task you&apos;re an Assignee of, from every project
          {mine && `, as of ${new Date(`${mine.today}T00:00`).toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}`}.
        </p>
      </header>

      {error && <div className="rounded-lg border border-red-500/30 bg-red-500/8 px-4 py-2.5 text-xs text-red-500">{error}</div>}
      {!mine ? (
        <p className="py-10 text-center text-sm text-ink-soft">Loading…</p>
      ) : count === 0 ? (
        <p className="rounded-xl border border-dashed border-line py-10 text-center text-sm text-ink-soft">
          You aren&apos;t an Assignee of anything Open.{" "}
          <button onClick={() => navigate({ page: "projects" })} className="text-accent hover:underline">
            Pick something up in Projects
          </button>
          .
        </p>
      ) : (
        GROUPS.map((group) => (
          <section key={group.key} className="flex flex-col gap-1.5">
            <h2
              className={`text-xs font-medium uppercase tracking-wide ${
                group.key === "overdue" && mine.overdue.length ? "text-red-500" : "text-ink-soft"
              }`}
            >
              {group.label} <span className="tabular-nums">{mine[group.key].length}</span>
            </h2>
            {mine[group.key].length === 0 ? (
              <p className="text-xs text-ink-soft">{group.empty}</p>
            ) : (
              <ul className="flex flex-col gap-1.5">
                {mine[group.key].map((task) => (
                  <Row key={task.id} task={task} timezone={me.timezone} />
                ))}
              </ul>
            )}
          </section>
        ))
      )}
    </div>
  );
}
