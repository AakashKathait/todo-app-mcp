"use client";

import { useCallback, useEffect, useState } from "react";
import { Icon } from "./icons";
import TaskRow from "./TaskRow";
import { buttonStyles } from "./ui";
import { api, ApiError } from "@/lib/api";
import { subscribeToChanges } from "@/lib/live";
import { navigate } from "@/lib/route";
import type { Member, MyTasks as MyTasksData, Task, TaskUpdate } from "@/lib/types";

const GROUPS: { key: keyof Omit<MyTasksData, "today">; label: string; tone?: string }[] = [
  { key: "overdue", label: "Overdue", tone: "text-red-500" },
  { key: "due_today", label: "Today" },
  { key: "upcoming", label: "Upcoming" },
  { key: "no_date", label: "No date" },
];

function greeting(name: string): string {
  const hour = new Date().getHours();
  const part = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  return `${part}, ${name.split(" ")[0]}`;
}

/**
 * My tasks, the home page: every Open, non-Archived Task and Subtask the
 * signed-in Member is an Assignee of, from every Project, grouped by when it's
 * due in their timezone. Opening one shows it beside the list.
 */
export default function MyTasks({ me, openTask, onNewTask }: { me: Member; openTask: string | null; onNewTask: () => void }) {
  const [mine, setMine] = useState<MyTasksData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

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

  const change = async (task: Task, patch: TaskUpdate) => {
    try {
      setNotice((await api.updateTask(task.id, patch)).warning);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
    }
    await load();
  };

  const count = mine ? GROUPS.reduce((sum, group) => sum + mine[group.key].length, 0) : 0;
  const today = mine ? new Date(`${mine.today}T00:00`) : null;

  return (
    <div className="flex min-h-full flex-col">
      <header className="flex flex-wrap items-end gap-3 border-b border-line px-4 py-5 sm:px-8">
        <div className="min-w-0 flex-1">
          <p className="text-xs text-ink-soft">
            {today?.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}
          </p>
          <h1 className="text-xl font-semibold tracking-tight">{greeting(me.display_name)}</h1>
          {mine && (
            <p className="mt-0.5 text-sm text-ink-soft">
              {count === 0
                ? "You aren't an Assignee of anything open."
                : `You're an Assignee of ${count} open ${count === 1 ? "task" : "tasks"}` +
                  (mine.overdue.length ? `, ${mine.overdue.length} overdue.` : ".")}
            </p>
          )}
        </div>
        <button onClick={onNewTask} className={buttonStyles.primary}>
          <Icon name="plus" className="size-3.5" /> New task
        </button>
      </header>

      <div className="flex flex-col gap-5 px-4 py-5 sm:px-8">
        {error && <p className="rounded-lg border border-red-500/30 bg-red-500/8 px-4 py-2 text-xs text-red-500">{error}</p>}
        {notice && (
          <p className="flex items-start justify-between gap-3 rounded-lg border border-orange-500/40 bg-orange-500/8 px-4 py-2 text-xs text-ink">
            <span>{notice} The change was made anyway.</span>
            <button onClick={() => setNotice(null)} aria-label="Dismiss" className="text-ink-soft hover:text-ink">
              ×
            </button>
          </p>
        )}

        {!mine ? (
          <p className="py-10 text-center text-sm text-ink-soft">Loading…</p>
        ) : count === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-line py-16 text-center">
            <Icon name="inbox" className="size-6 text-ink-soft" />
            <p className="text-sm text-ink">You&apos;re all clear.</p>
            <p className="max-w-xs text-xs text-ink-soft">
              Tasks you&apos;re an Assignee of show up here, from every project, grouped by when they&apos;re due.
            </p>
            <button onClick={() => navigate({ page: "projects" })} className={buttonStyles.secondary}>
              Browse projects
            </button>
          </div>
        ) : (
          GROUPS.filter((group) => mine[group.key].length > 0).map((group) => (
            <section key={group.key} aria-label={group.label}>
              <h2 className={`mb-1.5 flex items-center gap-2 px-1 text-xs font-medium ${group.tone ?? "text-ink"}`}>
                {group.label}
                <span className="tabular-nums text-ink-soft">{mine[group.key].length}</span>
              </h2>
              <ul className="rounded-lg border border-line bg-surface">
                {mine[group.key].map((task) => (
                  <TaskRow
                    key={task.id}
                    task={task}
                    timezone={me.timezone}
                    showProject
                    selected={openTask === task.identifier}
                    onOpen={() => navigate({ page: "mine", task: task.identifier })}
                    onSetStatus={(status) => void change(task, { status })}
                    onSetPriority={(priority) => void change(task, { priority })}
                  />
                ))}
              </ul>
            </section>
          ))
        )}
      </div>
    </div>
  );
}
