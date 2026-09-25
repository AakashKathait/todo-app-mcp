"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import KanbanBoard from "./KanbanBoard";
import Markdown from "./Markdown";
import NewTaskForm from "./NewTaskForm";
import StatsBar from "./StatsBar";
import ProjectSettings from "./ProjectSettings";
import TaskItem from "./TaskItem";
import { api, API_BASE, ApiError, TASK_PAGE } from "@/lib/api";
import { subscribeToChanges } from "@/lib/live";
import { isAdmin } from "@/lib/membership";
import type { Destination, Route } from "@/lib/route";
import type { Member, Project, Task, TaskCreate, TaskStats, TaskStatus, TaskUpdate } from "@/lib/types";

const FLASH_MS = 1600;
const SEARCH_DEBOUNCE_MS = 250;

type Filter = "all" | "open" | "closed";

// Open and Closed as CONTEXT.md defines them: Closed is Done or Cancelled.
const FILTERS: { key: Filter; label: string }[] = [
  { key: "open", label: "Open" },
  { key: "closed", label: "Closed" },
  { key: "all", label: "All" },
];

type View = "list" | "kanban";
const VIEW_KEY = "task-view";

/** The view this person last used. Browser storage can be missing or blocked, so fall back to the list. */
function savedView(): View {
  try {
    return window.localStorage.getItem(VIEW_KEY) === "kanban" ? "kanban" : "list";
  } catch {
    return "list";
  }
}

/** `id:updated_at` per task — cheap way to spot writes that came from elsewhere. */
function snapshot(tasks: Task[]): Map<string, string> {
  return new Map(tasks.map((task) => [task.id, task.updated_at]));
}

/**
 * One Project's Tasks, as a list or a Kanban board. Both views share the same
 * filters, so switching keeps them.
 */
export default function ProjectTaskList({
  project,
  projects,
  me,
  focus,
  go,
  onProjectsChanged,
}: {
  project: Project;
  /** The active Projects: where a Task can move. */
  projects: Project[];
  /** The signed-in Member: whose "today" it is, and who "Mine" means. */
  me: Member;
  /** A Task (and Activity entry) the URL points at, e.g. from a Notification. */
  focus: Route;
  go: (to: Destination) => void;
  /** Reload the Project list, after this Project is renamed, re-keyed, archived or deleted. */
  onProjectsChanged: () => Promise<void>;
}) {
  const readOnly = project.archived_at !== null;
  const [tasks, setTasks] = useState<Task[]>([]);
  const [stats, setStats] = useState<TaskStats | null>(null);
  // How many match in all; more than TASK_PAGE means the view shows only some.
  const [total, setTotal] = useState(0);
  const [view, setView] = useState<View>("list");
  const [showArchived, setShowArchived] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [focused, setFocused] = useState<Task | null>(null);
  const [onlyBlocked, setOnlyBlocked] = useState(false);
  // Something to tell the person about a change that went through (e.g. they started a Blocked Task).
  const [notice, setNotice] = useState<string | null>(null);
  const [members, setMembers] = useState<Member[]>([]);
  // "" for everyone's; otherwise a Member id.
  const [assignee, setAssignee] = useState("");
  const [filter, setFilter] = useState<Filter>("open");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [flashing, setFlashing] = useState<Set<string>>(new Set());
  const [lastSync, setLastSync] = useState<Date | null>(null);
  const [live, setLive] = useState(false);
  const [query, setQuery] = useState("");
  const [activeQuery, setActiveQuery] = useState("");

  const previous = useRef<Map<string, string> | null>(null);
  // The live subscription outlives renders and would otherwise close over a stale query.
  const queryRef = useRef("");
  const assigneeRef = useRef("");
  const filterRef = useRef<Filter>("open");
  const archivedRef = useRef(false);
  const blockedRef = useRef(false);
  const flashTimers = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());

  const markFlashing = useCallback((ids: string[]) => {
    if (ids.length === 0) return;

    setFlashing((current) => new Set([...current, ...ids]));

    for (const id of ids) {
      clearTimeout(flashTimers.current.get(id));
      flashTimers.current.set(
        id,
        setTimeout(() => {
          setFlashing((current) => {
            const next = new Set(current);
            next.delete(id);
            return next;
          });
          flashTimers.current.delete(id);
        }, FLASH_MS),
      );
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => setActiveQuery(query.trim()), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    queryRef.current = activeQuery;
  }, [activeQuery]);

  useEffect(() => {
    assigneeRef.current = assignee;
  }, [assignee]);

  useEffect(() => {
    filterRef.current = filter;
  }, [filter]);

  useEffect(() => {
    archivedRef.current = showArchived;
  }, [showArchived]);

  useEffect(() => {
    blockedRef.current = onlyBlocked;
  }, [onlyBlocked]);

  useEffect(() => setView(savedView()), []);

  const chooseView = (next: View) => {
    setView(next);
    try {
      window.localStorage.setItem(VIEW_KEY, next);
    } catch {
      /* a convenience only */
    }
  };

  // The Task a link points at, even if the current filters would hide it.
  useEffect(() => {
    if (!focus.task) {
      setFocused(null);
      return;
    }
    setView("list");
    api
      .getTask(focus.task)
      .then(setFocused)
      .catch(() => setFocused(null));
  }, [focus.task]);

  // Who can be assigned, and filtered by: the active Members.
  useEffect(() => {
    api
      .listMembers({ active: true })
      .then(setMembers)
      .catch(() => setMembers([]));
  }, []);

  /**
   * `silent` is set for refreshes that follow our own edits — the change is
   * already on screen, so highlighting it would be noise. An announced change
   * that isn't on screen yet is someone else's: another Member, or Claude.
   */
  const refresh = useCallback(
    async ({ silent = false } = {}) => {
      try {
        const search = queryRef.current;
        const who = assigneeRef.current;
        const statsFetch = api.stats(project.id);
        const { tasks: nextTasks, total: matching } = await api.listTasks({
          project: project.id,
          ...(search ? { search } : {}),
          ...(who ? { assignee: who } : {}),
          ...(blockedRef.current ? { blocked: "true" } : {}),
          ...(filterRef.current === "all" ? {} : { closed: String(filterRef.current === "closed") }),
          // An Archived Project's page shows all its Tasks, archived or not.
          ...(archivedRef.current ? { archived: "true" } : readOnly ? { archived: "any" } : {}),
        });

        if (!silent && previous.current) {
          const before = previous.current;
          const changed = nextTasks
            .filter((task) => before.get(task.id) !== task.updated_at)
            .map((task) => task.id);
          markFlashing(changed);
        }

        previous.current = snapshot(nextTasks);
        setTasks(nextTasks);
        setStats(await statsFetch);
        setTotal(matching);
        setError(null);
        setLastSync(new Date());
      } catch (caught) {
        setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
      } finally {
        setLoading(false);
      }
    },
    [markFlashing, project.id, readOnly],
  );

  // Initial load, and every time the search term or a filter changes.
  // Silent, because a different result set isn't a change anyone made — it's a
  // different question.
  useEffect(() => {
    void refresh({ silent: true });
  }, [activeQuery, assignee, filter, showArchived, onlyBlocked, refresh]);

  // Refetch whenever anyone changes a Task (ADR 0002). The announcement for our
  // own write usually lands after our silent refresh, so it finds nothing new.
  useEffect(() => {
    const unsubscribe = subscribeToChanges(() => void refresh(), setLive);
    const timers = flashTimers.current;

    return () => {
      unsubscribe();
      timers.forEach(clearTimeout);
      timers.clear();
    };
  }, [refresh]);

  async function mutate(action: () => Promise<unknown>) {
    try {
      await action();
      await refresh({ silent: true });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
      await refresh({ silent: true });
    }
  }

  const createTask = (payload: Omit<TaskCreate, "project">) =>
    mutate(() => api.createTask({ ...payload, project: project.id }));

  const setStatus = (task: Task, status: TaskStatus) => {
    // Paint the change immediately; the refresh right after settles the truth.
    setTasks((current) => current.map((item) => (item.id === task.id ? { ...item, status } : item)));
    void mutate(async () => setNotice((await api.updateTask(task.id, { status })).warning));
  };

  /**
   * Unlike the other mutations this one rethrows: TaskEditor closes itself only
   * on success, and otherwise keeps the person's text and explains what went
   * wrong (including a stale Description) in the form itself.
   */
  const saveTask = async (task: Task, patch: TaskUpdate) => {
    try {
      setNotice((await api.updateTask(task.id, patch)).warning);
      setError(null);
    } finally {
      await refresh({ silent: true });
    }
  };

  const archiveTask = (task: Task, archived: boolean) =>
    void mutate(() => (archived ? api.archiveTask(task.id) : api.unarchiveTask(task.id)));

  const deleteTask = (task: Task) => {
    setTasks((current) => current.filter((item) => item.id !== task.id));
    void mutate(() => api.deleteTask(task.id));
  };

  const projectChanged = async (next: Project) => {
    await onProjectsChanged();
    setSettingsOpen(false);
    if (next.key !== project.key) go({ project: next.key });
  };

  const visible = tasks;
  // Pinned above the list when a link points at a Task the filters leave out.
  const pinned = focused && focused.project_id === project.id && !tasks.some((task) => task.id === focused.id) ? focused : null;

  const item = (task: Task) => (
    <TaskItem
      key={task.id}
      task={task}
      me={me}
      members={members}
      projects={projects}
      flashing={flashing.has(task.id)}
      readOnly={readOnly}
      focusEntry={focused?.id === task.id ? (focus.entry ?? null) : undefined}
      onSetStatus={setStatus}
      onSave={saveTask}
      onArchive={archiveTask}
      onDelete={deleteTask}
      onChanged={() => refresh({ silent: true })}
    />
  );

  return (
    <div className="flex flex-col gap-4">
      <div className="-mb-2 flex items-center justify-between text-xs text-ink-soft">
        <button onClick={() => go({ page: "projects" })} className="hover:text-ink">
          ← Projects
        </button>
        {isAdmin(me) && (
          <button onClick={() => setSettingsOpen((open) => !open)} aria-expanded={settingsOpen} className="hover:text-ink">
            Project settings
          </button>
        )}
      </div>

      {settingsOpen && (
        <ProjectSettings
          project={project}
          onChanged={projectChanged}
          onDeleted={async () => {
            await onProjectsChanged();
            go({ page: "projects" });
          }}
          onClose={() => setSettingsOpen(false)}
        />
      )}

      <header className="flex items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">
            {project.name}
            <span className="rounded bg-surface-muted px-1.5 py-0.5 font-mono text-xs font-normal text-ink-soft">
              {project.key}
            </span>
          </h1>
          {project.description ? (
            <Markdown className="mt-1 text-xs text-ink-soft">{project.description}</Markdown>
          ) : (
            <p className="mt-0.5 text-xs text-ink-soft">
              Editable here or from Claude — changes made anywhere else show up as they happen, and light up.
            </p>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1.5 text-[11px] text-ink-soft">
          <span
            className={`size-1.5 rounded-full ${error ? "bg-red-500" : live ? "bg-emerald-500" : "bg-amber-500"}`}
            aria-hidden
          />
          {error
            ? "offline"
            : !lastSync
              ? "connecting…"
              : live
                ? `live · synced ${lastSync.toLocaleTimeString()}`
                : "not live — reload to catch up"}
        </div>
      </header>

      {/* An Archived Project's work is left out of stats, so there is nothing to show. */}
      {!readOnly && <StatsBar stats={stats} />}

      {readOnly ? (
        <p className="rounded-lg border border-dashed border-line px-4 py-2.5 text-xs text-ink-soft">
          This project is archived: its tasks are read-only, and nothing new can be added.
          {isAdmin(me) ? " Unarchive it from Project settings." : " An admin can unarchive it."}
        </p>
      ) : (
        <NewTaskForm onCreate={createTask} />
      )}

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/8 px-4 py-2.5 text-xs text-red-500">
          {error}
          {error.includes("reach the API") && (
            <span className="block text-ink-soft">
              Expected at <code>{API_BASE}</code> — start it with <code>backend/run.sh</code>.
            </span>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[12rem] flex-1">
          <svg
            viewBox="0 0 16 16"
            aria-hidden
            className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-ink-soft"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
          >
            <circle cx="7" cy="7" r="4.5" />
            <path d="m10.5 10.5 3 3" strokeLinecap="round" />
          </svg>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => event.key === "Escape" && setQuery("")}
            placeholder={`Search ${project.key}-… identifiers, titles and tags…`}
            aria-label="Search tasks"
            className="w-full rounded-lg border border-line bg-surface py-1.5 pl-9 pr-8 text-xs text-ink outline-none placeholder:text-ink-soft focus:border-accent"
          />
          {query && (
            <button
              onClick={() => setQuery("")}
              aria-label="Clear search"
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded px-1 text-sm leading-none text-ink-soft hover:text-ink"
            >
              ×
            </button>
          )}
        </div>

        <select
          value={assignee}
          onChange={(event) => setAssignee(event.target.value)}
          aria-label="Filter by assignee"
          className="rounded-lg border border-line bg-surface px-2 py-1.5 text-xs text-ink"
        >
          <option value="">Everyone&apos;s</option>
          <option value={me.id}>Assigned to me</option>
          {members
            .filter((member) => member.id !== me.id)
            .map((member) => (
              <option key={member.id} value={member.id}>
                Assigned to {member.display_name}
              </option>
            ))}
        </select>

        <label className="flex items-center gap-1.5 text-xs text-ink-soft">
          <input type="checkbox" checked={onlyBlocked} onChange={(event) => setOnlyBlocked(event.target.checked)} />
          Blocked
        </label>

        {!readOnly && (
          <label className="flex items-center gap-1.5 text-xs text-ink-soft">
            <input type="checkbox" checked={showArchived} onChange={(event) => setShowArchived(event.target.checked)} />
            Archived
          </label>
        )}

        <div className="flex items-center rounded-lg border border-line p-0.5" role="group" aria-label="View">
          {(["list", "kanban"] as const).map((option) => (
            <button
              key={option}
              onClick={() => chooseView(option)}
              aria-pressed={view === option}
              className={`rounded-md px-2.5 py-1 text-xs capitalize ${
                view === option ? "bg-surface-muted text-ink" : "text-ink-soft hover:text-ink"
              }`}
            >
              {option}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-1">
          {FILTERS.map(({ key, label }) => (
            <button
              key={key}
              onClick={() => setFilter(key)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                filter === key ? "bg-surface text-ink shadow-sm" : "text-ink-soft hover:text-ink"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {activeQuery && !loading && (
        <p className="-mt-1 text-[11px] text-ink-soft">
          {visible.length === 0
            ? `No matches for “${activeQuery}”.`
            : `${visible.length} ${visible.length === 1 ? "match" : "matches"} for “${activeQuery}”, best first.`}
        </p>
      )}

      {notice && (
        <div className="flex items-start justify-between gap-3 rounded-lg border border-orange-500/40 bg-orange-500/8 px-4 py-2 text-xs text-ink">
          <span>{notice} The change was made anyway.</span>
          <button onClick={() => setNotice(null)} aria-label="Dismiss" className="text-ink-soft hover:text-ink">
            ×
          </button>
        </div>
      )}

      {total > tasks.length && (
        <p className="rounded-lg border border-amber-500/40 bg-amber-500/8 px-4 py-2 text-xs text-ink">
          Showing the first {TASK_PAGE} of {total} tasks. Narrow the filters or search to see the rest.
        </p>
      )}

      {pinned && view === "list" && (
        <ul className="flex flex-col gap-2">
          <li className="text-[11px] text-ink-soft">Linked task (the current filters would hide it):</li>
          {item(pinned)}
        </ul>
      )}

      {loading ? (
        <p className="py-10 text-center text-sm text-ink-soft">Loading…</p>
      ) : view === "kanban" ? (
        <KanbanBoard
          tasks={visible}
          timezone={me.timezone}
          flashing={flashing}
          readOnly={readOnly}
          onSetStatus={setStatus}
          onOpen={(task) => go({ project: project.key, task: task.identifier })}
        />
      ) : visible.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line py-10 text-center text-sm text-ink-soft">
          {activeQuery
            ? `Nothing matches “${activeQuery}”${filter !== "all" ? ` in ${filter} tasks` : ""}.`
            : filter === "closed"
              ? "Nothing Done or Cancelled yet."
              : "All clear. Ask Claude to add something."}
        </p>
      ) : (
        <ul className="flex flex-col gap-2">{visible.map(item)}</ul>
      )}
    </div>
  );
}
