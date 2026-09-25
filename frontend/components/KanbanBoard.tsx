"use client";

import { useState } from "react";
import Assignees from "./Assignees";
import { BlockedBadge, DueLabel, PriorityBadge, Progress } from "./TaskBadges";
import { closedCount, isClosed, STATUS_LABELS, STATUSES } from "@/lib/labels";
import type { Task, TaskStatus } from "@/lib/types";

/**
 * One column per Status, in lifecycle order. Cards keep the order the API
 * returns (the shared computed order); there is no manual ordering. Dropping a
 * card in another column changes its Status through the same path as anywhere
 * else, so a refused change is reported by the parent and the refetch puts the
 * card back.
 */
export default function KanbanBoard({
  tasks,
  timezone,
  flashing,
  readOnly,
  onSetStatus,
  onOpen,
}: {
  tasks: Task[];
  timezone: string;
  flashing: Set<string>;
  /** In an Archived Project: no dragging, no Status changes. */
  readOnly: boolean;
  onSetStatus: (task: Task, status: TaskStatus) => void;
  /** Show this Task in the list view, with its Activity. */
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
    // Breaks out of the page's reading width so six columns fit; scrolls
    // sideways inside itself rather than making the page scroll.
    <div className="relative left-1/2 w-[min(80rem,calc(100vw-2.5rem))] -translate-x-1/2 overflow-x-auto pb-2">
      <div className="grid min-w-[60rem] grid-cols-6 gap-2">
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
              className={`flex min-h-40 flex-col gap-1.5 rounded-xl border p-2 transition ${
                over === status ? "border-accent bg-accent/8" : "border-line bg-surface-muted"
              }`}
            >
              <h2 className="flex items-center justify-between px-1 text-[11px] font-medium uppercase tracking-wide text-ink-soft">
                {STATUS_LABELS[status]}
                <span className="tabular-nums">{column.length}</span>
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
                  className={`flex flex-col gap-1 rounded-lg border border-line bg-surface p-2 text-xs shadow-sm ${
                    readOnly ? "" : "cursor-grab active:cursor-grabbing"
                  } ${dragging === task.id ? "opacity-50" : ""} ${flashing.has(task.id) ? "flash" : ""}`}
                >
                  <div className="flex items-center gap-1.5">
                    <span className="font-mono text-[10px] text-ink-soft">{task.identifier}</span>
                    <PriorityBadge priority={task.priority} />
                    <span className="ml-auto">
                      <Assignees members={task.assignees} />
                    </span>
                  </div>
                  <button
                    onClick={() => onOpen(task)}
                    className={`text-left leading-snug hover:underline ${isClosed(task.status) ? "text-ink-soft" : "text-ink"}`}
                  >
                    {task.title}
                  </button>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {task.blocked && <BlockedBadge blockers={task.blockers} />}
                    <Progress kind="subtasks" done={closedCount(task.subtasks)} total={task.subtasks.length} />
                    {task.due_date && !isClosed(task.status) && <DueLabel due={task.due_date} timezone={timezone} />}
                    {!readOnly && (
                      // Dragging needs a pointer; this does the same from the keyboard.
                      <select
                        value={task.status}
                        onChange={(event) => onSetStatus(task, event.target.value as TaskStatus)}
                        aria-label={`Status of ${task.identifier}`}
                        className="ml-auto rounded bg-transparent text-[10px] text-ink-soft hover:text-ink"
                      >
                        {STATUSES.map((value) => (
                          <option key={value} value={value}>
                            {STATUS_LABELS[value]}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>
                </article>
              ))}
            </section>
          );
        })}
      </div>
    </div>
  );
}
