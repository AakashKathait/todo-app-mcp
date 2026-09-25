"use client";

import { useState } from "react";
import Assignees from "./Assignees";
import { PriorityIcon, StatusIcon } from "./icons";
import { Dialog, buttonStyles, inputStyles, Menu } from "./ui";
import { api, ApiError } from "@/lib/api";
import { PRIORITIES, PRIORITY_LABELS, STATUS_LABELS, STATUSES } from "@/lib/labels";
import { parseTags } from "@/lib/tags";
import type { Member, Project, Task, TaskPriority, TaskStatus } from "@/lib/types";

/**
 * A new Task: the title first, then whatever else is already known. The
 * Project defaults to the one open; ⌘↵ creates it.
 */
export default function NewTaskDialog({
  projects,
  project,
  members,
  me,
  onClose,
  onCreated,
}: {
  projects: Project[];
  /** The Project to start in, when one is open. */
  project?: Project;
  members: Member[];
  me: Member;
  onClose: () => void;
  onCreated: (task: Task) => void;
}) {
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [projectId, setProjectId] = useState(project?.id ?? "");
  const [status, setStatus] = useState<TaskStatus>("todo");
  const [priority, setPriority] = useState<TaskPriority>("none");
  const [assignees, setAssignees] = useState<string[]>([]);
  const [due, setDue] = useState("");
  const [tags, setTags] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const chosen = members.filter((member) => assignees.includes(member.id));

  async function submit(event?: React.FormEvent) {
    event?.preventDefault();
    if (busy || !title.trim() || !projectId) return;
    setBusy(true);
    setError(null);
    try {
      const task = await api.createTask({
        project: projectId,
        title: title.trim(),
        description: description.trim() || null,
        status,
        priority,
        assignees,
        due_date: due || null,
        tags: parseTags(tags),
      });
      onCreated(task);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't create the task.");
    } finally {
      setBusy(false);
    }
  }

  const chip = "rounded-md border border-line px-2 py-1 text-xs";

  return (
    <Dialog title="New task" onClose={onClose} wide>
      <form
        onSubmit={submit}
        onKeyDown={(event) => event.key === "Enter" && (event.metaKey || event.ctrlKey) && void submit()}
        className="flex flex-col gap-3"
      >
        <input
          autoFocus
          value={title}
          onChange={(event) => setTitle(event.target.value)}
          placeholder="Task title"
          aria-label="Title"
          className="w-full bg-transparent text-lg font-medium text-ink outline-none placeholder:text-ink-soft"
        />
        <textarea
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          placeholder="Add a description (Markdown)…"
          aria-label="Description"
          rows={3}
          className="field-sizing-content min-h-20 w-full resize-y bg-transparent text-sm text-ink outline-none placeholder:text-ink-soft"
        />

        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
          <select
            value={projectId}
            onChange={(event) => setProjectId(event.target.value)}
            aria-label="Project"
            className={`${chip} bg-surface ${projectId ? "text-ink" : "text-ink-soft"}`}
          >
            {/* There's no default Project: work goes where someone chose to put it. */}
            {!projectId && (
              <option value="" disabled>
                Choose a project…
              </option>
            )}
            {projects.map((option) => (
              <option key={option.id} value={option.id}>
                {option.key} · {option.name}
              </option>
            ))}
          </select>
          <Menu
            label="Status"
            triggerClassName={chip}
            trigger={
              <>
                <StatusIcon status={status} /> {STATUS_LABELS[status]}
              </>
            }
            items={STATUSES.map((value) => ({
              key: value,
              label: STATUS_LABELS[value],
              icon: <StatusIcon status={value} />,
              selected: value === status,
              onSelect: () => setStatus(value),
            }))}
          />
          <Menu
            label="Priority"
            triggerClassName={chip}
            trigger={
              <>
                <PriorityIcon priority={priority} /> {PRIORITY_LABELS[priority]}
              </>
            }
            items={PRIORITIES.map((value) => ({
              key: value,
              label: PRIORITY_LABELS[value],
              icon: <PriorityIcon priority={value} />,
              selected: value === priority,
              onSelect: () => setPriority(value),
            }))}
          />
          <Menu
            label="Assignees"
            multiple
            triggerClassName={chip}
            trigger={
              chosen.length ? (
                <>
                  <Assignees members={chosen} /> {chosen.length === 1 ? chosen[0].display_name : `${chosen.length} people`}
                </>
              ) : (
                <span className="text-ink-soft">Assignee</span>
              )
            }
            items={members.map((member) => ({
              key: member.id,
              label: `${member.display_name}${member.id === me.id ? " (you)" : ""}`,
              icon: <Assignees members={[member]} />,
              selected: assignees.includes(member.id),
              onSelect: () =>
                setAssignees((current) =>
                  current.includes(member.id) ? current.filter((id) => id !== member.id) : [...current, member.id],
                ),
            }))}
          />
          <input
            type="date"
            value={due}
            onChange={(event) => setDue(event.target.value)}
            aria-label="Due date"
            className={`${chip} bg-surface text-ink`}
          />
          <input
            value={tags}
            onChange={(event) => setTags(event.target.value)}
            placeholder="tags, comma separated"
            aria-label="Tags"
            className={`${inputStyles} w-44 flex-none py-1 text-xs`}
          />
        </div>

        {error && <p className="text-xs text-red-500">{error}</p>}
        <div className="flex items-center justify-end gap-2">
          <span className="mr-auto text-[11px] text-ink-soft">⌘↵ to create</span>
          <button type="button" onClick={onClose} className={buttonStyles.ghost}>
            Cancel
          </button>
          <button type="submit" disabled={busy || !title.trim() || !projectId} className={buttonStyles.primary}>
            {busy ? "Creating…" : "Create task"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
