"use client";

import { useEffect, useRef, useState } from "react";
import type { Todo, TodoPriority, TodoStatus, TodoUpdate } from "@/lib/types";

const PRIORITIES: TodoPriority[] = ["low", "medium", "high"];
const STATUSES: TodoStatus[] = ["todo", "in_progress", "done"];

/** Match the backend's tag handling so an untouched field doesn't look changed. */
function normaliseTags(raw: string): string[] {
  const seen = new Set<string>();
  for (const tag of raw.split(",")) {
    const cleaned = tag.trim().toLowerCase();
    if (cleaned) seen.add(cleaned);
  }
  return [...seen];
}

function sameTags(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((tag, index) => tag === b[index]);
}

export default function TodoEditor({
  todo,
  onSave,
  onCancel,
}: {
  todo: Todo;
  onSave: (patch: TodoUpdate) => Promise<void>;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(todo.title);
  const [notes, setNotes] = useState(todo.notes ?? "");
  const [status, setStatus] = useState<TodoStatus>(todo.status);
  const [priority, setPriority] = useState<TodoPriority>(todo.priority);
  const [dueDate, setDueDate] = useState(todo.due_date ?? "");
  const [tags, setTags] = useState(todo.tags.join(", "));
  const [busy, setBusy] = useState(false);

  const titleRef = useRef<HTMLInputElement>(null);
  useEffect(() => titleRef.current?.select(), []);

  /** Send only what actually changed — a PATCH shouldn't rewrite untouched fields. */
  function buildPatch(): TodoUpdate {
    const patch: TodoUpdate = {};
    const trimmedTitle = title.trim();
    const trimmedNotes = notes.trim();
    const nextTags = normaliseTags(tags);

    if (trimmedTitle && trimmedTitle !== todo.title) patch.title = trimmedTitle;
    if (trimmedNotes !== (todo.notes ?? "")) patch.notes = trimmedNotes || null;
    if (status !== todo.status) patch.status = status;
    if (priority !== todo.priority) patch.priority = priority;
    if ((dueDate || null) !== todo.due_date) patch.due_date = dueDate || null;
    if (!sameTags(nextTags, todo.tags)) patch.tags = nextTags;

    return patch;
  }

  async function submit(event?: React.FormEvent) {
    event?.preventDefault();
    if (busy) return;

    if (!title.trim()) {
      titleRef.current?.focus();
      return;
    }

    const patch = buildPatch();
    if (Object.keys(patch).length === 0) {
      onCancel();
      return;
    }

    setBusy(true);
    try {
      await onSave(patch);
    } finally {
      setBusy(false);
    }
  }

  function onKeyDown(event: React.KeyboardEvent) {
    if (event.key === "Escape") {
      event.preventDefault();
      onCancel();
    } else if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) {
      event.preventDefault();
      void submit();
    }
  }

  const field =
    "w-full rounded-md border border-line bg-surface-muted px-2 py-1.5 text-xs text-ink outline-none focus:border-accent";

  return (
    <form onSubmit={submit} onKeyDown={onKeyDown} className="flex flex-col gap-2">
      <input
        ref={titleRef}
        value={title}
        onChange={(event) => setTitle(event.target.value)}
        placeholder="Title"
        className={`${field} text-sm font-medium`}
      />

      <textarea
        value={notes}
        onChange={(event) => setNotes(event.target.value)}
        placeholder="Notes"
        rows={2}
        className={`${field} resize-y`}
      />

      <div className="flex flex-wrap gap-2">
        <label className="flex items-center gap-1.5">
          <span className="text-[11px] text-ink-soft">Status</span>
          <select
            value={status}
            onChange={(event) => setStatus(event.target.value as TodoStatus)}
            className="rounded-md border border-line bg-surface-muted px-2 py-1 text-xs text-ink"
          >
            {STATUSES.map((value) => (
              <option key={value} value={value}>
                {value.replace("_", " ")}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-1.5">
          <span className="text-[11px] text-ink-soft">Priority</span>
          <select
            value={priority}
            onChange={(event) => setPriority(event.target.value as TodoPriority)}
            className="rounded-md border border-line bg-surface-muted px-2 py-1 text-xs text-ink"
          >
            {PRIORITIES.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-1.5">
          <span className="text-[11px] text-ink-soft">Due</span>
          <input
            type="date"
            value={dueDate}
            onChange={(event) => setDueDate(event.target.value)}
            className="rounded-md border border-line bg-surface-muted px-2 py-1 text-xs text-ink"
          />
          {dueDate && (
            <button
              type="button"
              onClick={() => setDueDate("")}
              className="text-[11px] text-ink-soft hover:text-ink"
            >
              clear
            </button>
          )}
        </label>
      </div>

      <input
        value={tags}
        onChange={(event) => setTags(event.target.value)}
        placeholder="tags, comma separated"
        className={field}
      />

      <div className="flex items-center gap-2">
        <button
          type="submit"
          disabled={busy || !title.trim()}
          className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-white transition disabled:opacity-40"
        >
          {busy ? "Saving…" : "Save"}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="rounded-lg px-3 py-1.5 text-xs text-ink-soft hover:text-ink"
        >
          Cancel
        </button>
        <span className="ml-auto text-[10px] text-ink-soft">⌘↵ save · esc cancel</span>
      </div>
    </form>
  );
}
