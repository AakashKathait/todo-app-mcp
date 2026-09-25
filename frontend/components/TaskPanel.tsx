"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import ActivityList from "./ActivityList";
import Assignees from "./Assignees";
import { Icon } from "./icons";
import Markdown from "./Markdown";
import TaskDetails from "./TaskDetails";
import { PriorityMenu, StatusMenu } from "./TaskRow";
import { buttonStyles, Menu, useEscape } from "./ui";
import { api, ApiError } from "@/lib/api";
import { subscribeToChanges } from "@/lib/live";
import { isAdmin } from "@/lib/membership";
import { navigate } from "@/lib/route";
import { parseTags } from "@/lib/tags";
import type { Member, Project, Task, TaskUpdate } from "@/lib/types";

function messageOf(caught: unknown): string {
  return caught instanceof ApiError ? caught.message : "Something went wrong.";
}

/** One labelled property in the panel's side column. */
function Property({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[4.75rem_1fr] items-center gap-2 text-sm">
      <span className="text-xs text-ink-soft">{label}</span>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

/** The title, edited where it's shown: Enter or leaving the field saves, Escape puts it back. */
function Title({ task, readOnly, onSave }: { task: Task; readOnly: boolean; onSave: (title: string) => void }) {
  const [draft, setDraft] = useState(task.title);
  useEffect(() => setDraft(task.title), [task.title]);
  const save = () => {
    const title = draft.trim();
    if (title && title !== task.title) onSave(title);
    else setDraft(task.title);
  };
  return (
    <textarea
      value={draft}
      readOnly={readOnly}
      rows={1}
      aria-label="Title"
      onChange={(event) => setDraft(event.target.value.replace(/\n/g, " "))}
      onBlur={save}
      onKeyDown={(event) => {
        if (event.key === "Enter") {
          event.preventDefault();
          event.currentTarget.blur();
        }
        if (event.key === "Escape") {
          event.preventDefault();
          setDraft(task.title);
          event.currentTarget.blur();
        }
      }}
      className="field-sizing-content w-full resize-none bg-transparent text-xl font-semibold leading-snug text-ink outline-none"
    />
  );
}

/**
 * The Description: Markdown, shown rendered. Editing names the version it
 * started from; if someone else saved a newer one meanwhile, their version is
 * shown beside this person's unsaved text so they can choose.
 */
function Description({ task, readOnly, onSaved }: { task: Task; readOnly: boolean; onSaved: (task: Task) => void }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [base, setBase] = useState({ text: "", version: 0 });
  const [theirs, setTheirs] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const start = () => {
    setDraft(task.description ?? "");
    setBase({ text: task.description ?? "", version: task.description_version });
    setTheirs(null);
    setError(null);
    setEditing(true);
  };

  const save = async () => {
    if (draft.trim() === base.text) return setEditing(false);
    setBusy(true);
    setError(null);
    try {
      onSaved(await api.updateTask(task.id, { description: draft.trim() || null, description_version: base.version }));
      setEditing(false);
    } catch (caught) {
      const latest =
        caught instanceof ApiError && caught.status === 409 ? await api.getTask(task.id).catch(() => null) : null;
      if (latest && latest.description_version !== base.version) {
        setTheirs(latest.description ?? "");
        setBase({ text: latest.description ?? "", version: latest.description_version });
      } else {
        setError(messageOf(caught));
      }
    } finally {
      setBusy(false);
    }
  };

  if (!editing) {
    return task.description ? (
      <div
        // A click edits, unless it was on a link in the text.
        onClick={(event) => !readOnly && !(event.target as HTMLElement).closest("a") && start()}
        className={`group/description relative rounded-lg px-1 py-1 text-sm leading-relaxed text-ink ${readOnly ? "" : "cursor-text hover:bg-surface-muted"}`}
      >
        <Markdown>{task.description}</Markdown>
        {!readOnly && (
          <button
            onClick={start}
            className="absolute right-1 top-1 rounded px-1.5 py-0.5 text-[11px] text-ink-soft opacity-0 transition hover:text-ink focus:opacity-100 group-hover/description:opacity-100"
          >
            Edit
          </button>
        )}
      </div>
    ) : readOnly ? null : (
      <button onClick={start} className="w-full rounded-lg px-1 py-1 text-left text-sm text-ink-soft hover:bg-surface-muted">
        Add a description…
      </button>
    );
  }

  return (
    <div className="flex flex-col gap-2">
      <textarea
        autoFocus
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) void save();
          if (event.key === "Escape") {
            event.preventDefault();
            setEditing(false);
          }
        }}
        rows={6}
        placeholder="Markdown: **bold**, lists, links, `code`…"
        className="field-sizing-content min-h-32 w-full resize-y rounded-lg border border-line bg-surface px-3 py-2 text-sm leading-relaxed text-ink outline-none focus:border-accent"
      />
      {theirs !== null && (
        <div className="flex flex-col gap-2 rounded-lg border border-amber-500/40 bg-amber-500/8 p-3 text-xs text-ink">
          <p>
            Someone else changed the description while you were editing, so nothing was saved. Their version is below;
            yours is still in the box. Save again to replace theirs, or take theirs.
          </p>
          <div className="rounded-md border border-line bg-surface px-3 py-2 text-ink-soft">
            {theirs ? <Markdown>{theirs}</Markdown> : <em>(empty)</em>}
          </div>
          <button
            type="button"
            onClick={() => {
              setDraft(theirs);
              setTheirs(null);
            }}
            className="self-start text-accent hover:underline"
          >
            Use theirs instead
          </button>
        </div>
      )}
      {error && <p className="text-xs text-red-500">{error}</p>}
      <div className="flex items-center gap-2">
        <button onClick={() => void save()} disabled={busy} className={buttonStyles.primary}>
          {busy ? "Saving…" : "Save"}
        </button>
        <button onClick={() => setEditing(false)} className={buttonStyles.ghost}>
          Cancel
        </button>
        <span className="ml-auto text-[11px] text-ink-soft">⌘↵ to save · Esc to cancel</span>
      </div>
    </div>
  );
}

/** Tags as removable chips, with a field to add more (Enter or comma). */
function Tags({ tags, readOnly, onChange }: { tags: string[]; readOnly: boolean; onChange: (tags: string[]) => void }) {
  const [draft, setDraft] = useState("");
  const add = () => {
    const next = parseTags([...tags, draft].join(","));
    setDraft("");
    if (next.length !== tags.length) onChange(next);
  };
  return (
    <div className="flex flex-wrap items-center gap-1">
      {tags.map((tag) => (
        <span key={tag} className="inline-flex items-center gap-1 rounded-full border border-line px-2 py-0.5 text-xs text-ink">
          {tag}
          {!readOnly && (
            <button onClick={() => onChange(tags.filter((other) => other !== tag))} aria-label={`Remove ${tag}`} className="text-ink-soft hover:text-ink">
              ×
            </button>
          )}
        </span>
      ))}
      {!readOnly && (
        <input
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === ",") {
              event.preventDefault();
              add();
            }
            // Escape drops a half-typed tag (leaving the field would add it).
            if (event.key === "Escape" && draft) {
              event.preventDefault();
              setDraft("");
            }
          }}
          onBlur={() => draft.trim() && add()}
          placeholder={tags.length ? "Add…" : "Add a tag…"}
          aria-label="Add a tag"
          className="w-20 min-w-0 flex-1 bg-transparent px-1 py-0.5 text-xs text-ink outline-none placeholder:text-ink-soft"
        />
      )}
    </div>
  );
}

/**
 * A Task, open on the right of the page: everything about it, each property
 * changed where it's shown. It follows the URL (`…/WEB-42`) and refreshes when
 * anyone changes the Task.
 */
export default function TaskPanel({
  taskRef,
  entry,
  me,
  members,
  projects,
  onClose,
}: {
  /** The Task identifier (or alias, or id) the URL names. */
  taskRef: string;
  /** An Activity entry to pick out (from a Notification). */
  entry: string | null;
  me: Member;
  /** Active Members: who can be assigned. */
  members: Member[];
  /** Active Projects: where the Task can move. */
  projects: Project[];
  onClose: () => void;
}) {
  const [task, setTask] = useState<Task | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  // Escape leaves a field first (keeping what's typed there), then closes the
  // panel. Clicks elsewhere don't close it: the list stays usable beside it,
  // and clicking another task just switches to it.
  useEscape(true, (event) => {
    const field = (event.target as HTMLElement).closest?.("input, textarea, select, [contenteditable='true']");
    if (field instanceof HTMLElement) field.blur();
    else onClose();
  });
  // Changes are sent one after another, so the server applies them in the order
  // they were made, and only the newest one's response is shown. The Assignees
  // are kept here too, so quick toggles build on each other rather than on
  // what the last render showed.
  const pending = useRef<Promise<void>>(Promise.resolve());
  const latestChange = useRef(0);
  const assigneeIds = useRef<string[]>([]);
  useEffect(() => {
    if (task) assigneeIds.current = task.assignees.map((a) => a.id);
  }, [task]);

  const load = useCallback(async () => {
    try {
      setTask(await api.getTask(taskRef));
      setError(null);
    } catch (caught) {
      setError(messageOf(caught));
    }
  }, [taskRef]);

  useEffect(() => {
    setTask(null);
    setNotice(null);
    void load();
  }, [load]);

  // Refresh when the Task changes, or a Task shown in it does (a Subtask, a
  // blocker, the parent), since its progress and Blocked state follow theirs.
  useEffect(() => {
    if (!task) return;
    const shown = new Set([
      task.id,
      ...(task.parent ? [task.parent.id] : []),
      ...task.subtasks.map((sub) => sub.id),
      ...task.blockers.map((other) => other.id),
      ...task.blocking.map((other) => other.id),
    ]);
    return subscribeToChanges(({ taskIds }) => taskIds.some((id) => shown.has(id)) && void load());
  }, [load, task]);

  const update = async (patch: TaskUpdate) => {
    if (!task) return;
    const change = ++latestChange.current;
    const sent = pending.current.then(() => api.updateTask(task.id, patch));
    pending.current = sent.then(
      () => undefined,
      () => undefined,
    );
    try {
      const updated = await sent;
      if (change !== latestChange.current) return;
      setTask(updated);
      setNotice(updated.warning);
      setError(null);
      // A move gives it a new identifier: follow it.
      if (updated.identifier !== task.identifier) navigate({ project: updated.project_key, task: updated.identifier });
    } catch (caught) {
      setError(messageOf(caught));
      await load();
    }
  };

  const act = async (action: () => Promise<unknown>, after?: () => void) => {
    try {
      await action();
      after?.();
      await load();
    } catch (caught) {
      setError(messageOf(caught));
    }
  };

  // Archived itself can be brought back; in an Archived Project (one that isn't
  // among the active ones) it's read-only, whether or not it was archived too.
  const readOnly = Boolean(
    task && task.archived && (!task.archived_at || !projects.some((project) => project.id === task.project_id)),
  );
  const choices = task
    ? [...members, ...task.assignees.filter((a) => !members.some((m) => m.id === a.id))]
    : members;

  return (
    <aside
      aria-label={task ? `${task.identifier} ${task.title}` : "Task"}
      className="fixed inset-y-0 right-0 z-30 flex w-full flex-col border-l border-line bg-surface shadow-2xl md:w-[min(56rem,calc(100vw-16rem))]"
    >
      <header className="flex items-center gap-2 border-b border-line px-4 py-2.5 text-xs text-ink-soft">
        {task && (
          <nav className="flex min-w-0 items-center gap-1 whitespace-nowrap" aria-label="Where this task is">
            <button
              onClick={() => navigate({ project: task.project_key })}
              className="max-w-[10rem] truncate rounded px-1 hover:bg-surface-muted hover:text-ink"
            >
              {projects.find((p) => p.id === task.project_id)?.name ?? task.project_key}
            </button>
            {task.parent && (
              <>
                <Icon name="chevron" className="size-3" />
                <button
                  onClick={() => navigate({ project: task.project_key, task: task.parent!.identifier })}
                  className="truncate rounded px-1 hover:bg-surface-muted hover:text-ink"
                  title={task.parent.title}
                >
                  {task.parent.identifier}
                </button>
              </>
            )}
            <Icon name="chevron" className="size-3" />
            <span className="font-mono text-ink">{task.identifier}</span>
          </nav>
        )}
        <span className="ml-auto flex items-center gap-1">
          {task && (
            <>
              <button
                onClick={() => void navigator.clipboard?.writeText(`${window.location.origin}/#/${task.project_key}/${task.identifier}`)}
                className={buttonStyles.ghost}
                title="Copy a link to this task"
              >
                <Icon name="link" />
              </button>
              {!readOnly && (
                <button
                  onClick={() => void act(() => (task.archived_at ? api.unarchiveTask(task.id) : api.archiveTask(task.id)))}
                  className={buttonStyles.ghost}
                  title={task.archived_at ? "Unarchive" : "Archive: hide it from lists, keep its Activity"}
                >
                  <Icon name="archive" />
                  {task.archived_at ? "Unarchive" : "Archive"}
                </button>
              )}
              {isAdmin(me) && (
                <button
                  onClick={() => {
                    const sure = window.confirm(
                      `Delete ${task.identifier} “${task.title}” permanently, with its Subtasks, Activity and Comments? ` +
                        "This can't be undone. Archive it instead to keep it recoverable.",
                    );
                    if (sure) void act(() => api.deleteTask(task.id), onClose);
                  }}
                  className={`${buttonStyles.ghost} hover:text-red-500`}
                  title="Delete permanently (admins)"
                >
                  <Icon name="trash" />
                </button>
              )}
            </>
          )}
          <button onClick={onClose} className={buttonStyles.ghost} aria-label="Close" title="Close (Esc)">
            <Icon name="close" />
          </button>
        </span>
      </header>

      {!task ? (
        <p className="p-6 text-sm text-ink-soft">{error ?? "Loading…"}</p>
      ) : (
        // Title top-left, properties down the right, everything else under the
        // title. On phones that becomes one column: title, properties, the rest.
        <div className="grid min-h-0 flex-1 content-start overflow-y-auto md:grid-cols-[1fr_18rem] md:grid-rows-[auto_1fr]">
          <div className="flex min-w-0 flex-col gap-3 px-6 pt-5 md:col-start-1 md:row-start-1">
            {task.archived && (
              <p className="rounded-lg border border-dashed border-line px-3 py-2 text-xs text-ink-soft">
                {readOnly
                  ? "This task's project is archived, so it's read-only."
                  : "Archived: hidden from lists, search and stats until it's unarchived."}
              </p>
            )}
            {notice && (
              <p className="flex items-start justify-between gap-3 rounded-lg border border-orange-500/40 bg-orange-500/8 px-3 py-2 text-xs text-ink">
                <span>{notice} The change was made anyway.</span>
                <button onClick={() => setNotice(null)} aria-label="Dismiss" className="text-ink-soft hover:text-ink">
                  ×
                </button>
              </p>
            )}
            {error && <p className="text-xs text-red-500">{error}</p>}

            <Title task={task} readOnly={readOnly} onSave={(title) => void update({ title })} />
          </div>

          <div className="flex min-w-0 flex-col gap-4 px-6 pb-8 pt-3 md:col-start-1 md:row-start-2">
            <Description task={task} readOnly={readOnly} onSaved={setTask} />
            <TaskDetails task={task} readOnly={readOnly} onChanged={load} />

            <section className="flex flex-col gap-2 border-t border-line pt-4">
              <h3 className="text-xs font-medium text-ink-soft">Activity</h3>
              <ActivityList
                taskId={task.id}
                version={task.updated_at}
                meId={me.id}
                readOnly={readOnly}
                highlight={entry}
                members={members}
              />
            </section>
          </div>

          <div className="row-start-2 flex flex-col gap-3 border-y border-line bg-surface-muted/50 px-5 py-4 md:col-start-2 md:row-span-2 md:row-start-1 md:border-y-0 md:border-l md:py-5">
            <Property label="Status">
              <StatusMenu status={task.status} showLabel disabled={readOnly} onChange={(status) => void update({ status })} />
            </Property>
            <Property label="Priority">
              <PriorityMenu priority={task.priority} showLabel disabled={readOnly} onChange={(priority) => void update({ priority })} />
            </Property>
            <Property label="Assignees">
              <Menu
                label="Assignees"
                multiple
                disabled={readOnly}
                triggerClassName="px-2 py-1 text-sm"
                trigger={
                  task.assignees.length ? (
                    <span className="flex items-center gap-2">
                      <Assignees members={task.assignees} />
                      <span className="truncate">{task.assignees.map((a) => a.display_name.split(" ")[0]).join(", ")}</span>
                    </span>
                  ) : (
                    <span className="text-ink-soft">Nobody</span>
                  )
                }
                items={choices.map((member) => ({
                  key: member.id,
                  label: `${member.display_name}${member.id === me.id ? " (you)" : ""}`,
                  icon: <Assignees members={[member]} />,
                  selected: task.assignees.some((a) => a.id === member.id),
                  onSelect: () => {
                    const ids = assigneeIds.current;
                    assigneeIds.current = ids.includes(member.id)
                      ? ids.filter((id) => id !== member.id)
                      : [...ids, member.id];
                    void update({ assignees: assigneeIds.current });
                  },
                }))}
              />
            </Property>
            <Property label="Due">
              <span className="flex items-center gap-1">
                <input
                  type="date"
                  value={task.due_date ?? ""}
                  disabled={readOnly}
                  onChange={(event) => void update({ due_date: event.target.value || null })}
                  aria-label="Due date"
                  className="w-[8.25rem] rounded-md bg-transparent px-1.5 py-1 text-sm text-ink hover:bg-surface-muted"
                />
                {task.due_date && !readOnly && (
                  <button onClick={() => void update({ due_date: null })} className="text-xs text-ink-soft hover:text-ink" aria-label="Clear due date">
                    ×
                  </button>
                )}
              </span>
            </Property>
            <Property label="Tags">
              <Tags tags={task.tags} readOnly={readOnly} onChange={(tags) => void update({ tags })} />
            </Property>
            <Property label="Project">
              <Menu
                label="Move to another project"
                disabled={readOnly || task.parent !== null}
                triggerClassName="px-2 py-1 text-sm"
                trigger={<span className="truncate">{projects.find((p) => p.id === task.project_id)?.name ?? task.project_key}</span>}
                items={projects.map((project) => ({
                  key: project.id,
                  label: project.name,
                  hint: project.key,
                  selected: project.id === task.project_id,
                  onSelect: () => project.id !== task.project_id && void update({ project: project.id }),
                }))}
              />
            </Property>
            {task.parent && <p className="text-[11px] text-ink-soft">Subtasks move with their parent.</p>}
            <div className="mt-2 hidden border-t border-line pt-3 text-[11px] leading-relaxed text-ink-soft md:block">
              Created {new Date(task.created_at).toLocaleDateString()}
              <br />
              Updated {new Date(task.updated_at).toLocaleString()}
            </div>
          </div>
        </div>
      )}
    </aside>
  );
}
