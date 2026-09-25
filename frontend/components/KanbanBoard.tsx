"use client";

import { useState } from "react";
import Assignees from "./Assignees";
import { PriorityIcon, StatusIcon } from "./icons";
import { DueLabel } from "./DueLabel";
import { closedCount, isClosed, STATUS_LABELS, STATUSES } from "@/lib/labels";
import type { Task, TaskStatus } from "@/lib/types";

/**
 * One column per Status, in lifecycle order. Cards keep the order the API
 * returns (the shared computed order); there is no manual ordering. Dropping a
 * card in another column changes its Status through the same path as anywhere
 * else, so a refused change is reported by the parent and the refetch puts the
 * card back. Clicking a card opens the Task.
 */
export default function KanbanBoard({
  tasks,
  timezone,
  flashing,
  readOnly,
  selected,
  onSetStatus,
  onOpen,
}: {
  tasks: Task[];
  timezone: string;
  flashing: Set<string>;
  /** In an Archived Project: no dragging, no Status changes. */
  readOnly: boolean;
  /** The identifier of the Task that's open, if any. */
  selected: string | null;
  onSetStatus: (task: Task, status: TaskStatus) => void;
  onOpen: (task: Task) => void;
}) {
  const [dragging, setDragging] = useState<string | null>(null);
  const [over, setOver] = useState<TaskStatus | null>(null);

  const drop = (status: TaskStatus) => {
    const task = tasks.find((candidate) => candidate.id === dragging);
    setDragging(null);
    setOver(null);
    if (task && task.status !== status) onSetStatus(task, status);
  };

  return (
    // Scrolls sideways inside itself on narrow screens, never the whole page.
    <div className="overflow-x-auto pb-2">
      <div className="grid min-w-[66rem] grid-cols-6 gap-3">
        {STATUSES.map((status) => {
          const column = tasks.filter((task) => task.status === status);
          return (
            <section
              key={status}
              aria-label={STATUS_LABELS[status]}
              onDragOver={(event) => {
                if (readOnly || !dragging) return;
                event.preventDefault();
                setOver(status);
              }}
              onDragLeave={() => setOver((current) => (current === status ? null : current))}
              onDrop={(event) => {
                event.preventDefault();
                drop(status);
              }}
              className={`flex min-h-48 flex-col gap-2 rounded-xl p-2 transition ${
                over === status ? "bg-accent/10 ring-1 ring-accent/50" : "bg-surface-muted"
              }`}
            >
              <h2 className="flex items-center gap-2 px-1 py-0.5 text-xs font-medium text-ink">
                <StatusIcon status={status} />
                {STATUS_LABELS[status]}
                <span className="tabular-nums text-ink-soft">{column.length}</span>
              </h2>
              {column.map((task) => (
                <article
                  key={task.id}
                  draggable={!readOnly}
                  onDragStart={(event) => {
                    event.dataTransfer.effectAllowed = "move";
                    event.dataTransfer.setData("text/plain", task.identifier);
                    setDragging(task.id);
                  }}
                  onDragEnd={() => {
                    setDragging(null);
                    setOver(null);
                  }}
                  onClick={() => onOpen(task)}
                  onKeyDown={(event) => event.key === "Enter" && onOpen(task)}
                  tabIndex={0}
                  aria-label={`${task.identifier} ${task.title}`}
                  className={`flex cursor-pointer flex-col gap-2 rounded-lg border bg-surface p-2.5 text-sm shadow-sm outline-none transition hover:border-accent/50 focus-visible:border-accent ${
                    selected === task.identifier ? "border-accent" : "border-line"
                  } ${dragging === task.id ? "opacity-50" : ""} ${flashing.has(task.id) ? "flash" : ""}`}
                >
                  <div className="flex items-center gap-1.5 text-[11px] text-ink-soft">
                    <span className="font-mono">{task.identifier}</span>
                    <span className="ml-auto">
                      <Assignees members={task.assignees} />
                    </span>
                  </div>
                  <p className={`leading-snug ${isClosed(task.status) ? "text-ink-soft" : "text-ink"}`}>{task.title}</p>
                  <div className="flex flex-wrap items-center gap-2 text-[11px] text-ink-soft">
                    <PriorityIcon priority={task.priority} />
                    {task.blocked && (
                      <span className="rounded bg-orange-500/15 px-1.5 py-0.5 text-[10px] font-medium text-orange-700 dark:text-orange-300">
                        Blocked
                      </span>
                    )}
                    {task.subtasks.length > 0 && (
                      <span title="Subtasks closed">
                        ⤷ {closedCount(task.subtasks)}/{task.subtasks.length}
                      </span>
                    )}
                    {task.due_date && !isClosed(task.status) && <DueLabel due={task.due_date} timezone={timezone} />}
                  </div>
                </article>
              ))}
              {column.length === 0 && (
                <p className="rounded-lg border border-dashed border-line px-2 py-4 text-center text-[11px] text-ink-soft">
                  {readOnly ? "Nothing here" : "Drop a task here"}
                </p>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
