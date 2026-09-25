"use client";

import { useEffect, useRef, useState } from "react";
import ActivityList from "./ActivityList";
import Assignees from "./Assignees";
import Markdown from "./Markdown";
import { BlockedBadge, DueLabel, PriorityBadge, Progress, StatusBadge } from "./TaskBadges";
import TaskDetails from "./TaskDetails";
import TaskEditor from "./TaskEditor";
import { closedCount, isClosed, STATUS_LABELS, STATUSES } from "@/lib/labels";
import { isAdmin } from "@/lib/membership";
import type { Member, Project, Task, TaskStatus, TaskUpdate } from "@/lib/types";

const action = "rounded-md px-2 py-1 text-[11px] text-ink-soft hover:bg-surface-muted hover:text-ink";

export default function TaskItem({
  task,
  me,
  members,
  projects,
  flashing,
  readOnly,
  focusEntry,
  onSetStatus,
  onSave,
  onArchive,
  onDelete,
  onChanged,
}: {
  task: Task;
  me: Member;
  members: Member[];
  /** Where it could be moved: the active Projects. */
  projects: Project[];
  flashing: boolean;
  /** In an Archived Project: shown, never changed. */
  readOnly: boolean;
  /** Set when a link (a Notification) points here: open the Activity at this entry. */
  focusEntry?: string | null;
  onSetStatus: (task: Task, status: TaskStatus) => void;
  onSave: (task: Task, patch: TaskUpdate) => Promise<void>;
  onArchive: (task: Task, archived: boolean) => void;
  onDelete: (task: Task) => void;
  /** Refetch after a change made inside the details (Subtasks, Checklist, Dependencies). */
  onChanged: () => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [showActivity, setShowActivity] = useState(focusEntry !== undefined);
  const done = task.status === "done";
  const closed = isClosed(task.status);
  const row = useRef<HTMLLIElement>(null);

  useEffect(() => {
    if (focusEntry === undefined) return;
    setShowActivity(true);
    row.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  }, [focusEntry]);

  if (editing) {
    return (
      <li className="rounded-xl border border-accent/40 bg-surface px-4 py-3">
        <TaskEditor
          task={task}
          members={members}
          projects={projects}
          onCancel={() => setEditing(false)}
          onSave={async (patch) => {
            await onSave(task, patch);
            setEditing(false);
          }}
        />
      </li>
    );
  }

  const deletePermanently = () => {
    const sure = window.confirm(
      `Delete ${task.identifier} “${task.title}” permanently, with its Activity and Comments? ` +
        "This can't be undone. Archive it instead to keep it recoverable.",
    );
    if (sure) onDelete(task);
  };

  return (
    <li
      ref={row}
      className={`group flex scroll-mt-4 items-start gap-3 rounded-xl border bg-surface px-4 py-3 transition ${
        flashing ? "flash" : ""
      } ${focusEntry !== undefined ? "border-accent/60" : "border-line"} ${task.archived ? "opacity-70" : ""}`}
    >
      <button
        onClick={() => onSetStatus(task, closed ? "todo" : "done")}
        disabled={readOnly}
        aria-label={closed ? `Reopen ${task.title}` : `Mark ${task.title} done`}
        className={`mt-0.5 grid size-[18px] shrink-0 place-items-center rounded-full border transition disabled:opacity-50 ${
          done ? "border-accent bg-accent text-white" : "border-line hover:border-accent"
        }`}
      >
        {done && (
          <svg viewBox="0 0 12 12" className="size-2.5" fill="none" stroke="currentColor" strokeWidth="2.5">
            <path d="M2 6.5 4.5 9 10 3" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        )}
      </button>

      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="font-mono text-[11px] text-ink-soft">{task.identifier}</span>
          <button
            onClick={() => !readOnly && setEditing(true)}
            title={readOnly ? undefined : "Edit this task"}
            className={`text-left text-sm decoration-dotted underline-offset-2 ${readOnly ? "" : "hover:underline"} ${
              closed ? "text-ink-soft line-through" : "text-ink"
            }`}
          >
            {task.title}
          </button>
          <PriorityBadge priority={task.priority} />
          <StatusBadge status={task.status} />
          {task.blocked && <BlockedBadge blockers={task.blockers} />}
          {task.archived_at && (
            <span className="rounded border border-line px-1.5 py-0.5 text-[10px] uppercase text-ink-soft">Archived</span>
          )}
          <Assignees members={task.assignees} />
          {task.due_date && !closed && <DueLabel due={task.due_date} timezone={me.timezone} />}
          <Progress kind="subtasks" done={closedCount(task.subtasks)} total={task.subtasks.length} />
          <Progress kind="checklist" done={task.checklist.filter((item) => item.checked).length} total={task.checklist.length} />
          {task.parent && <span className="text-[11px] text-ink-soft">in {task.parent.identifier}</span>}
        </div>

        {task.description && <Markdown className="mt-1 text-xs leading-relaxed text-ink-soft">{task.description}</Markdown>}

        {task.tags.length > 0 && (
          <div className="mt-1.5 flex flex-wrap gap-1">
            {task.tags.map((tag) => (
              <span key={tag} className="rounded bg-surface-muted px-1.5 py-0.5 text-[10px] text-ink-soft">
                #{tag}
              </span>
            ))}
          </div>
        )}

        {showActivity && (
          <div className="mt-2 flex flex-col gap-2">
            <TaskDetails task={task} readOnly={readOnly} onChanged={onChanged} />
            <ActivityList
              taskId={task.id}
              version={task.updated_at}
              meId={me.id}
              readOnly={readOnly}
              highlight={focusEntry ?? null}
              members={members}
            />
          </div>
        )}
      </div>

      <div className="flex shrink-0 flex-wrap items-center justify-end gap-1 opacity-0 transition group-hover:opacity-100 focus-within:opacity-100">
        {!readOnly && (
          <select
            value={task.status}
            onChange={(event) => onSetStatus(task, event.target.value as TaskStatus)}
            aria-label={`Status of ${task.title}`}
            className="rounded-md bg-transparent px-1 py-1 text-[11px] text-ink-soft hover:bg-surface-muted hover:text-ink"
          >
            {STATUSES.map((value) => (
              <option key={value} value={value}>
                {STATUS_LABELS[value]}
              </option>
            ))}
          </select>
        )}
        <button onClick={() => setShowActivity((open) => !open)} aria-expanded={showActivity} className={action}>
          Details
        </button>
        {!readOnly && (
          <>
            <button onClick={() => setEditing(true)} aria-label={`Edit ${task.title}`} className={action}>
              Edit
            </button>
            <button
              onClick={() => onArchive(task, !task.archived_at)}
              aria-label={`${task.archived_at ? "Unarchive" : "Archive"} ${task.title}`}
              className={action}
            >
              {task.archived_at ? "Unarchive" : "Archive"}
            </button>
          </>
        )}
        {isAdmin(me) && (
          <button
            onClick={deletePermanently}
            aria-label={`Delete ${task.title} permanently`}
            className="rounded-md px-2 py-1 text-[11px] text-ink-soft hover:bg-red-500/10 hover:text-red-500"
          >
            Delete
          </button>
        )}
      </div>
    </li>
  );
}
