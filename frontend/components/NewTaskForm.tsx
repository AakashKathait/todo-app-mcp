"use client";

import { useState } from "react";
import { PRIORITIES, PRIORITY_LABELS } from "@/lib/labels";
import { parseTags } from "@/lib/tags";
import type { TaskCreate, TaskPriority } from "@/lib/types";

export default function NewTaskForm({
  onCreate,
}: {
  onCreate: (payload: Omit<TaskCreate, "project">) => Promise<void>;
}) {
  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState<TaskPriority>("none");
  const [dueDate, setDueDate] = useState("");
  const [tags, setTags] = useState("");
  const [busy, setBusy] = useState(false);
  const [expanded, setExpanded] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!title.trim() || busy) return;

    setBusy(true);
    try {
      await onCreate({
        title: title.trim(),
        priority,
        due_date: dueDate || null,
        tags: parseTags(tags),
      });
      setTitle("");
      setDueDate("");
      setTags("");
      setPriority("none");
      setExpanded(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="rounded-xl border border-line bg-surface p-2">
      <div className="flex items-center gap-2">
        <input
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          onFocus={() => setExpanded(true)}
          placeholder="Add a task…"
          className="min-w-0 flex-1 bg-transparent px-3 py-2 text-sm outline-none placeholder:text-ink-soft"
        />
        <button
          type="submit"
          disabled={!title.trim() || busy}
          className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white transition disabled:opacity-40"
        >
          {busy ? "Adding…" : "Add"}
        </button>
      </div>

      {expanded && (
        <div className="flex flex-wrap items-center gap-2 border-t border-line px-3 pt-2 pb-1 text-sm">
          <label className="flex items-center gap-1.5 text-ink-soft">
            <span className="text-xs">Priority</span>
            <select
              value={priority}
              onChange={(event) => setPriority(event.target.value as TaskPriority)}
              className="rounded-md border border-line bg-surface px-2 py-1 text-xs text-ink"
            >
              {PRIORITIES.map((level) => (
                <option key={level} value={level}>
                  {PRIORITY_LABELS[level]}
                </option>
              ))}
            </select>
          </label>

          <label className="flex items-center gap-1.5 text-ink-soft">
            <span className="text-xs">Due</span>
            <input
              type="date"
              value={dueDate}
              onChange={(event) => setDueDate(event.target.value)}
              className="rounded-md border border-line bg-surface px-2 py-1 text-xs text-ink"
            />
          </label>

          <input
            value={tags}
            onChange={(event) => setTags(event.target.value)}
            placeholder="tags, comma separated"
            className="min-w-[10rem] flex-1 rounded-md border border-line bg-surface px-2 py-1 text-xs outline-none placeholder:text-ink-soft"
          />
        </div>
      )}
    </form>
  );
}
