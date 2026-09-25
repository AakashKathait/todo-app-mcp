"use client";

import { useEffect, useRef, useState } from "react";
import Markdown from "./Markdown";
import { api, ApiError } from "@/lib/api";
import { PRIORITIES, PRIORITY_LABELS, STATUS_LABELS, STATUSES } from "@/lib/labels";
import { parseTags } from "@/lib/tags";
import type { MemberRef, Project, Task, TaskPriority, TaskStatus, TaskUpdate } from "@/lib/types";

function sameTags(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((tag, index) => tag === b[index]);
}

function sameMembers(a: Set<string>, b: string[]): boolean {
  return a.size === b.length && b.every((id) => a.has(id));
}

export default function TaskEditor({
  task,
  members,
  projects,
  onSave,
  onCancel,
}: {
  task: Task;
  /** Where it could be moved: the active Projects. */
  projects: Project[];
  /** Everyone who could be newly assigned: the active Members. */
  members: MemberRef[];
  onSave: (patch: TaskUpdate) => Promise<void>;
  onCancel: () => void;
}) {
  // The Task as it was when the editor opened. Changes are worked out against
  // this, not the live `task`, so a field someone else changed meanwhile is
  // left as they set it unless this person changed it too.
  const [opened] = useState(task);
  const [title, setTitle] = useState(task.title);
  const [projectId, setProjectId] = useState(task.project_id);
  const [description, setDescription] = useState(task.description ?? "");
  const [status, setStatus] = useState<TaskStatus>(task.status);
  const [priority, setPriority] = useState<TaskPriority>(task.priority);
  const [dueDate, setDueDate] = useState(task.due_date ?? "");
  const [tags, setTags] = useState(task.tags.join(", "));
  const [assignees, setAssignees] = useState(() => new Set(task.assignees.map((member) => member.id)));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // The Description this edit is based on (text and version), and, after a
  // save is refused as stale, the newer Description someone else saved.
  const [baseDescription, setBaseDescription] = useState(task.description ?? "");
  const [baseVersion, setBaseVersion] = useState(task.description_version);
  const [theirs, setTheirs] = useState<string | null>(null);

  // A Deactivated Member who is already an Assignee stays listed, so they can be removed.
  const choices = [
    ...members,
    ...opened.assignees.filter((assignee) => !members.some((member) => member.id === assignee.id)),
  ];

  const titleRef = useRef<HTMLInputElement>(null);
  useEffect(() => titleRef.current?.select(), []);

  /** Send only what actually changed — a PATCH shouldn't rewrite untouched fields. */
  function buildPatch(): TaskUpdate {
    const patch: TaskUpdate = {};
    const trimmedTitle = title.trim();
    const trimmedDescription = description.trim();
    const nextTags = parseTags(tags);

    if (projectId !== opened.project_id) patch.project = projectId;
    if (trimmedTitle && trimmedTitle !== opened.title) patch.title = trimmedTitle;
    if (trimmedDescription !== baseDescription) {
      patch.description = trimmedDescription || null;
      patch.description_version = baseVersion;
    }
    if (status !== opened.status) patch.status = status;
    if (priority !== opened.priority) patch.priority = priority;
    if ((dueDate || null) !== opened.due_date) patch.due_date = dueDate || null;
    if (!sameTags(nextTags, opened.tags)) patch.tags = nextTags;
    if (!sameMembers(assignees, opened.assignees.map((member) => member.id))) patch.assignees = [...assignees];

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
    setError(null);
    try {
      await onSave(patch);
    } catch (caught) {
      // A refusal (409) may be a stale Description: someone else changed it.
      // Then keep this person's draft, show theirs, and base the next save on
      // theirs so saving again is a choice. Any other refusal is just shown.
      const latest =
        caught instanceof ApiError && caught.status === 409 ? await api.getTask(task.id).catch(() => null) : null;
      if (latest && latest.description_version !== baseVersion) {
        setTheirs(latest.description ?? "");
        setBaseDescription(latest.description ?? "");
        setBaseVersion(latest.description_version);
      } else {
        setError(caught instanceof ApiError ? caught.message : "Couldn't save. Your changes are still here.");
      }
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
        value={description}
        onChange={(event) => setDescription(event.target.value)}
        placeholder="Description (Markdown)"
        rows={4}
        className={`${field} resize-y font-mono`}
      />

      {theirs !== null && (
        <div className="flex flex-col gap-1.5 rounded-md border border-amber-500/40 bg-amber-500/8 p-2 text-xs">
          <p className="text-ink">
            Someone else changed the description while you were editing, so nothing was saved. Their version is
            below; yours is still in the box above. Save again to replace theirs with yours, or take theirs.
          </p>
          <div className="rounded border border-line bg-surface px-2 py-1.5 text-ink-soft">
            {theirs ? <Markdown>{theirs}</Markdown> : <em>(empty)</em>}
          </div>
          <button
            type="button"
            onClick={() => {
              setDescription(theirs);
              setTheirs(null);
            }}
            className="self-start text-[11px] text-accent hover:underline"
          >
            Use theirs instead
          </button>
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <label className="flex items-center gap-1.5" title="Moving gives it a new identifier; the old one keeps working.">
          <span className="text-[11px] text-ink-soft">Project</span>
          <select
            value={projectId}
            onChange={(event) => setProjectId(event.target.value)}
            className="rounded-md border border-line bg-surface-muted px-2 py-1 text-xs text-ink"
          >
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.key} · {project.name}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-1.5">
          <span className="text-[11px] text-ink-soft">Status</span>
          <select
            value={status}
            onChange={(event) => setStatus(event.target.value as TaskStatus)}
            className="rounded-md border border-line bg-surface-muted px-2 py-1 text-xs text-ink"
          >
            {STATUSES.map((value) => (
              <option key={value} value={value}>
                {STATUS_LABELS[value]}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-1.5">
          <span className="text-[11px] text-ink-soft">Priority</span>
          <select
            value={priority}
            onChange={(event) => setPriority(event.target.value as TaskPriority)}
            className="rounded-md border border-line bg-surface-muted px-2 py-1 text-xs text-ink"
          >
            {PRIORITIES.map((value) => (
              <option key={value} value={value}>
                {PRIORITY_LABELS[value]}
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

      <fieldset className="flex flex-wrap items-center gap-1.5">
        <legend className="sr-only">Assignees</legend>
        <span className="text-[11px] text-ink-soft">Assignees</span>
        {choices.map((member) => {
          const chosen = assignees.has(member.id);
          return (
            <button
              key={member.id}
              type="button"
              aria-pressed={chosen}
              onClick={() =>
                setAssignees((current) => {
                  const next = new Set(current);
                  if (chosen) next.delete(member.id);
                  else next.add(member.id);
                  return next;
                })
              }
              className={`rounded-full border px-2 py-0.5 text-[11px] transition ${
                chosen ? "border-accent bg-accent/12 text-accent" : "border-line text-ink-soft hover:text-ink"
              }`}
            >
              {member.display_name}
              {member.deactivated_at && " (deactivated)"}
            </button>
          );
        })}
      </fieldset>

      {error && <p className="text-xs text-red-500">{error}</p>}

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
