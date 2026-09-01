"use client";

import { useState } from "react";
import TodoEditor from "./TodoEditor";
import type { Todo, TodoStatus, TodoUpdate } from "@/lib/types";

const PRIORITY_STYLES: Record<Todo["priority"], string> = {
  high: "bg-red-500/12 text-red-600 dark:text-red-400",
  medium: "bg-amber-500/12 text-amber-600 dark:text-amber-400",
  low: "bg-slate-500/12 text-ink-soft",
};

const NEXT_STATUS: Record<TodoStatus, TodoStatus> = {
  todo: "in_progress",
  in_progress: "done",
  done: "todo",
};

function formatDue(due: string): { label: string; overdue: boolean } {
  // due is a plain YYYY-MM-DD, so compare in local time and avoid UTC drift.
  const [year, month, day] = due.split("-").map(Number);
  const date = new Date(year, month - 1, day);
  const today = new Date();
  today.setHours(0, 0, 0, 0);

  const days = Math.round((date.getTime() - today.getTime()) / 86_400_000);
  const label =
    days === 0 ? "today" : days === 1 ? "tomorrow" : days === -1 ? "yesterday" : days < 0 ? `${-days}d overdue` : `in ${days}d`;

  return { label, overdue: days < 0 };
}

export default function TodoItem({
  todo,
  flashing,
  onToggleStatus,
  onDelete,
  onSave,
}: {
  todo: Todo;
  flashing: boolean;
  onToggleStatus: (todo: Todo, status: TodoStatus) => void;
  onDelete: (todo: Todo) => void;
  onSave: (todo: Todo, patch: TodoUpdate) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const done = todo.status === "done";
  const due = todo.due_date ? formatDue(todo.due_date) : null;

  if (editing) {
    return (
      <li className="rounded-xl border border-accent/40 bg-surface px-4 py-3">
        <TodoEditor
          todo={todo}
          onCancel={() => setEditing(false)}
          onSave={async (patch) => {
            await onSave(todo, patch);
            setEditing(false);
          }}
        />
      </li>
    );
  }

  return (
    <li
      className={`group flex items-start gap-3 rounded-xl border border-line bg-surface px-4 py-3 transition ${
        flashing ? "flash" : ""
      }`}
    >
      <button
        onClick={() => onToggleStatus(todo, done ? "todo" : "done")}
        aria-label={done ? `Reopen ${todo.title}` : `Complete ${todo.title}`}
        className={`mt-0.5 grid size-[18px] shrink-0 place-items-center rounded-full border transition ${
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
          <button
            onClick={() => setEditing(true)}
            title="Edit this todo"
            className={`text-left text-sm hover:underline decoration-dotted underline-offset-2 ${
              done ? "text-ink-soft line-through" : "text-ink"
            }`}
          >
            {todo.title}
          </button>

          <span className={`rounded px-1.5 py-0.5 text-[10px] font-medium uppercase ${PRIORITY_STYLES[todo.priority]}`}>
            {todo.priority}
          </span>

          {todo.status === "in_progress" && (
            <span className="rounded bg-accent/12 px-1.5 py-0.5 text-[10px] font-medium uppercase text-accent">
              in progress
            </span>
          )}

          {due && !done && (
            <span className={`text-[11px] ${due.overdue ? "font-medium text-red-500" : "text-ink-soft"}`}>
              {due.label}
            </span>
          )}
        </div>

        {todo.notes && <p className="mt-1 text-xs leading-relaxed text-ink-soft">{todo.notes}</p>}

        {todo.tags.length > 0 && (
          <div className="mt-1.5 flex flex-wrap gap-1">
            {todo.tags.map((tag) => (
              <span key={tag} className="rounded bg-surface-muted px-1.5 py-0.5 text-[10px] text-ink-soft">
                #{tag}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="flex shrink-0 items-center gap-1 opacity-0 transition group-hover:opacity-100 focus-within:opacity-100">
        {!done && (
          <button
            onClick={() => onToggleStatus(todo, NEXT_STATUS[todo.status])}
            className="rounded-md px-2 py-1 text-[11px] text-ink-soft hover:bg-surface-muted hover:text-ink"
          >
            {todo.status === "todo" ? "Start" : "Finish"}
          </button>
        )}
        <button
          onClick={() => setEditing(true)}
          aria-label={`Edit ${todo.title}`}
          className="rounded-md px-2 py-1 text-[11px] text-ink-soft hover:bg-surface-muted hover:text-ink"
        >
          Edit
        </button>
        <button
          onClick={() => onDelete(todo)}
          aria-label={`Delete ${todo.title}`}
          className="rounded-md px-2 py-1 text-[11px] text-ink-soft hover:bg-red-500/10 hover:text-red-500"
        >
          Delete
        </button>
      </div>
    </li>
  );
}
