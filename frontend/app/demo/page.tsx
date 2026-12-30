"use client";

import Link from "next/link";
import { useState } from "react";
import KanbanBoard from "@/components/KanbanBoard";
import { STATUSES, STATUS_LABELS, PRIORITIES, PRIORITY_LABELS } from "@/lib/labels";
import type { Task, TaskStatus } from "@/lib/types";

function card(number: number, title: string, status: TaskStatus, person = "Guest"): Task {
  const id = `WEB-${number}`;
  const timestamp = "2026-01-01T12:00:00Z";
  return {
    id, identifier: id, project_id: "demo", project_key: "WEB", title, status,
    description: null, description_version: 1, priority: "medium", due_date: null,
    tags: [], assignees: [{id: person, display_name: person, deactivated_at: null}],
    parent: null, subtasks: [], blocked: false, blockers: [], blocking: [], checklist: [],
    created_at: timestamp, updated_at: timestamp, completed_at: null, cancelled_at: null,
    archived_at: null, archived: false,
  };
}

const guestOnly = process.env.NEXT_PUBLIC_GUEST_ONLY === "true";

const samples = [
  card(1, "Collect beta feedback", "backlog", "Sam Lee"),
  card(2, "Record the walkthrough", "todo", "Mira Rao"),
  card(3, "Check mobile checkout", "todo"),
  card(4, "Polish the pricing page", "in_progress", "Sam Lee"),
  card(5, "Review copy", "in_review"),
  card(6, "Choose a launch date", "done", "Mira Rao"),
];

const field = "min-w-0 rounded-lg border border-line bg-surface p-2.5 text-base";
const button = "rounded-lg bg-accent px-4 py-2.5 font-medium text-white dark:text-black disabled:opacity-50";

// This page has no workspace session, network writes or access to private tasks.
export default function Demo() {
  const [tasks, setTasks] = useState(samples);
  const [selected, setSelected] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const current = tasks.find(t => t.id === selected);
  const complete = tasks.filter(t => t.status === "done").length;
  function update(task: Task, changes: Partial<Pick<Task, "status" | "priority">>) {
    setTasks(previous => previous.map(t => t.id === task.id ? {...t, ...changes} : t));
  }
  function reset() {
    setTasks(samples);
    setSelected(null);
    setTitle("");
  }
  return (
    <main className="mx-auto max-w-7xl space-y-6 p-4 text-sm sm:p-9">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <span className="font-semibold">Task Manager · Guest demo</span>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          <Link href="/mcp-guide" target="_blank" rel="noopener" className="font-medium text-accent hover:underline">
            MCP guide<span className="sr-only"> (opens in a new tab)</span>
          </Link>
          <button onClick={reset} className="underline">Reset board</button>
          {!guestOnly && <Link href="/" className="underline">Sign in</Link>}
        </div>
      </header>
      <section className="space-y-4 rounded-2xl border border-line bg-surface p-5">
        <h1 className="text-2xl font-semibold">Website launch</h1>
        <p>Drag a card or tap it to change its status and priority. Your edits stay in this tab until you reload.</p>
        <form className="flex gap-2" onSubmit={event => {
          event.preventDefault();
          if (!title.trim()) return;
          const task = card(tasks.length + 1, title.trim(), "backlog");
          setTasks([task, ...tasks]);
          setSelected(task.id);
          setTitle("");
        }}>
          <input className={field + " flex-1"} aria-label="Task title" maxLength={96}
            placeholder="New task" value={title} onChange={e => setTitle(e.target.value)} />
          <button className={button} disabled={!title.trim()}>Add task</button>
        </form>
        {current && (
          <div className="flex flex-wrap items-center gap-3 border-t border-line pt-4">
            <strong className="min-w-0 flex-auto break-words">{current.identifier} · {current.title}</strong>
            <select aria-label="Status" className={field} value={current.status}
              onChange={e => update(current, {status: e.target.value as TaskStatus})}>
              {STATUSES.map(s => <option key={s} value={s}>{STATUS_LABELS[s]}</option>)}
            </select>
            <select aria-label="Priority" className={field} value={current.priority}
              onChange={e => update(current, {priority: e.target.value as Task["priority"]})}>
              {PRIORITIES.map(p => <option key={p} value={p}>{PRIORITY_LABELS[p]}</option>)}
            </select>
            <button onClick={() => setSelected(null)} className="p-2 underline">Close</button>
          </div>
        )}
        <p role="status" className="text-ink-soft">{complete} of {tasks.length} complete</p>
        <progress aria-label="Project progress" className="block h-2 w-full accent-accent" value={complete} max={tasks.length} />
      </section>
      <div className="rounded-2xl border border-line bg-surface p-3 [overflow-wrap:anywhere]">
        <KanbanBoard tasks={tasks} timezone="UTC" flashing={new Set()} readOnly={false} selected={selected}
          onSetStatus={(task, status) => update(task, {status})} onOpen={task => setSelected(task.id)} />
      </div>
      <p className="text-ink-soft">
        {guestOnly
          ? "This board uses sample tasks. Sign-in, shared workspaces and MCP are disabled in this demo."
          : "This demo uses sample tasks. Shared workspaces and the 17 MCP tools for Claude require a connected member account."}{" "}
        <Link className="underline" href="/mcp-guide" target="_blank" rel="noopener">Learn how to connect</Link>
      </p>
    </main>
  );
}
