"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Assignees from "./Assignees";
import { Icon, StatusIcon } from "./icons";
import Insights from "./Insights";
import KanbanBoard from "./KanbanBoard";
import Markdown from "./Markdown";
import ProjectSettings from "./ProjectSettings";
import TaskRow from "./TaskRow";
import { buttonStyles, Dialog, Menu, Segmented, Toggle } from "./ui";
import { api, ApiError, TASK_PAGE } from "@/lib/api";
import { STATUS_LABELS } from "@/lib/labels";
import { subscribeToChanges } from "@/lib/live";
import { isAdmin } from "@/lib/membership";
import type { Destination } from "@/lib/route";
import type { Member, Project, Task, TaskStats, TaskUpdate } from "@/lib/types";

const FLASH_MS = 1600;
const SEARCH_DEBOUNCE_MS = 250;

// Open and Closed as CONTEXT.md defines them: Closed is Done or Cancelled.
type Filter = "open" | "closed" | "all";
type View = "list" | "kanban";

const VIEW_KEY = "task-view";
const INSIGHTS_KEY = "show-insights";

/** A per-person preference kept in the browser. Storage can be missing or blocked, so fall back. */
function remembered<T extends string>(key: string, allowed: readonly T[], fallback: T): T {
  try {
    const value = window.localStorage.getItem(key) as T | null;
    return value && allowed.includes(value) ? value : fallback;
  } catch {
    return fallback;
  }
}

function remember(key: string, value: string) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    /* a convenience only */
  }
}

/** `id:updated_at` per task — cheap way to spot writes that came from elsewhere. */
function snapshot(tasks: Task[]): Map<string, string> {
  return new Map(tasks.map((task) => [task.id, task.updated_at]));
}

interface Group {
  /** Absent for search results, which stay in match order. */
  status?: Task["status"];
  tasks: Task[];
}

/**
 * Tasks in the API's order (Status first), cut into runs of one Status. Search
 * results come ranked by match instead, so they stay one list.
 */
function grouped(tasks: Task[], searching: boolean): Group[] {
  if (searching) return [{ tasks }];
  const groups: Group[] = [];
  for (const task of tasks) {
    const last = groups[groups.length - 1];
    if (last && last.status === task.status) last.tasks.push(task);
    else groups.push({ status: task.status, tasks: [task] });
  }
  return groups;
}

/**
 * One Project: its Tasks as a list grouped by Status, or as a Kanban board,
 * with the same filters for both. Opening a Task shows it beside the list.
 */
export default function ProjectPage({
  project,
  projects,
  me,
  members,
  openTask,
  go,
  onProjectsChanged,
  onNewTask,
}: {
  project: Project;
  /** The active Projects. */
  projects: Project[];
  me: Member;
  /** Active Members: who can be assigned, and filtered by. */
  members: Member[];
  /** The Task the URL has open, if any. */
  openTask: string | null;
  go: (to: Destination) => void;
  onProjectsChanged: () => Promise<void>;
  onNewTask: () => void;
}) {
  const readOnly = project.archived_at !== null;
  const [tasks, setTasks] = useState<Task[]>([]);
  const [stats, setStats] = useState<TaskStats | null>(null);
  // How many match in all; more than TASK_PAGE means the view shows only some.
  const [total, setTotal] = useState(0);
  const [view, setView] = useState<View>("list");
  const [showInsights, setShowInsights] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [filter, setFilter] = useState<Filter>("open");
  const [assignee, setAssignee] = useState("");
  const [onlyBlocked, setOnlyBlocked] = useState(false);
  const [showArchived, setShowArchived] = useState(false);
  const [query, setQuery] = useState("");
  const [activeQuery, setActiveQuery] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [flashing, setFlashing] = useState<Set<string>>(new Set());
  const [live, setLive] = useState(false);

  // The live subscription outlives renders, so it reads the filters from here.
  const filters = useRef({ query: "", assignee: "", filter: "open" as Filter, blocked: false, archived: false });
  filters.current = { query: activeQuery, assignee, filter, blocked: onlyBlocked, archived: showArchived };
  const previous = useRef<Map<string, string> | null>(null);
  const flashTimers = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());

  useEffect(() => {
    setView(remembered(VIEW_KEY, ["list", "kanban"] as const, "list"));
    setShowInsights(remembered(INSIGHTS_KEY, ["yes", "no"] as const, "yes") === "yes");
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => setActiveQuery(query.trim()), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [query]);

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

  /**
   * `silent` is for refreshes after this person's own edits: the change is
   * already on screen. An announced change that isn't is someone else's —
   * another Member, or Claude — and lights up.
   */
  const refresh = useCallback(
    async ({ silent = false } = {}) => {
      const { query: search, assignee: who, filter: which, blocked, archived } = filters.current;
      try {
        const statsFetch = api.stats(project.id);
        const { tasks: next, total: matching } = await api.listTasks({
          project: project.id,
          ...(search ? { search } : {}),
          ...(who ? { assignee: who } : {}),
          ...(blocked ? { blocked: "true" } : {}),
          ...(which === "all" ? {} : { closed: String(which === "closed") }),
          // An Archived Project's page shows all its Tasks, archived or not.
          ...(archived ? { archived: "true" } : readOnly ? { archived: "any" } : {}),
        });
        if (!silent && previous.current) {
          const before = previous.current;
          markFlashing(next.filter((task) => before.get(task.id) !== task.updated_at).map((task) => task.id));
        }
        previous.current = snapshot(next);
        setTasks(next);
        setTotal(matching);
        setStats(await statsFetch);
        setError(null);
      } catch (caught) {
        setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
      } finally {
        setLoading(false);
      }
    },
    [markFlashing, project.id, readOnly],
  );

  // A different question (search or filter) isn't a change anyone made: silent.
  useEffect(() => {
    void refresh({ silent: true });
  }, [activeQuery, assignee, filter, onlyBlocked, showArchived, refresh]);

  // Refetch whenever anyone changes anything (ADR 0002).
  useEffect(() => {
    const unsubscribe = subscribeToChanges(() => void refresh(), setLive);
    const timers = flashTimers.current;
    return () => {
      unsubscribe();
      timers.forEach(clearTimeout);
      timers.clear();
    };
  }, [refresh]);

  const change = async (task: Task, patch: TaskUpdate) => {
    // Paint it straight away; the refresh right after settles the truth.
    setTasks((current) => current.map((item) => (item.id === task.id ? { ...item, ...(patch as Partial<Task>) } : item)));
    try {
      setNotice((await api.updateTask(task.id, patch)).warning);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
    }
    await refresh({ silent: true });
  };

  const open = (task: Task) => go({ project: project.key, task: task.identifier });
  const who = members.find((member) => member.id === assignee);

  return (
    <div className="flex min-h-full flex-col">
      <header className="flex flex-col gap-3 border-b border-line px-4 py-4 sm:flex-row sm:items-start sm:px-8">
        <div className="min-w-0 flex-1">
          <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight">
            <span className="rounded-md bg-surface-muted px-1.5 py-0.5 font-mono text-xs font-normal text-ink-soft ring-1 ring-line">
              {project.key}
            </span>
            <span className="truncate">{project.name}</span>
            {readOnly && <span className="rounded border border-line px-1.5 py-0.5 text-[10px] font-normal uppercase text-ink-soft">Archived</span>}
          </h1>
          {project.description && (
            <Markdown className="mt-1 line-clamp-2 max-w-3xl text-sm text-ink-soft">{project.description}</Markdown>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Segmented
            label="View"
            value={view}
            onChange={(next) => {
              setView(next);
              remember(VIEW_KEY, next);
            }}
            options={[
              { value: "list", label: <><Icon name="list" className="size-3.5" /> List</> },
              { value: "kanban", label: <><Icon name="kanban" className="size-3.5" /> Kanban</> },
            ]}
          />
          <button
            onClick={() => {
              setShowInsights(!showInsights);
              remember(INSIGHTS_KEY, showInsights ? "no" : "yes");
            }}
            aria-pressed={showInsights}
            className={`${buttonStyles.ghost} ${showInsights ? "bg-surface-muted text-ink" : ""}`}
            title="Insights: how this project is going"
          >
            <Icon name="chart" />
          </button>
          {isAdmin(me) && (
            <button onClick={() => setSettingsOpen(true)} className={buttonStyles.ghost} title="Project settings">
              <Icon name="gear" />
            </button>
          )}
          {!readOnly && (
            <button onClick={onNewTask} className={buttonStyles.primary}>
              <Icon name="plus" className="size-3.5" /> New task
            </button>
          )}
        </div>
      </header>

      <div className="flex flex-col gap-3 px-4 py-3 sm:px-8">
        {showInsights && !readOnly && <Insights stats={stats} />}

        <div className="flex flex-wrap items-center gap-2">
          <label className="relative min-w-[12rem] flex-1 sm:max-w-xs">
            <Icon name="search" className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-ink-soft" />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => event.key === "Escape" && query && (event.preventDefault(), setQuery(""))}
              placeholder={`Search, or jump to ${project.key}-12…`}
              aria-label="Search tasks"
              className="w-full rounded-lg border border-line bg-surface py-1.5 pl-8 pr-2 text-xs text-ink outline-none placeholder:text-ink-soft focus:border-accent"
            />
          </label>
          <Segmented
            label="Open or closed"
            value={filter}
            onChange={setFilter}
            options={[
              { value: "open", label: "Open", title: "Everything not Done or Cancelled" },
              { value: "closed", label: "Closed", title: "Done or Cancelled" },
              { value: "all", label: "All" },
            ]}
          />
          <Menu
            label="Filter by assignee"
            triggerClassName={`border px-2.5 py-1 text-xs ${assignee ? "border-accent/50 bg-accent/10 text-accent" : "border-line text-ink-soft"}`}
            trigger={
              who ? (
                <>
                  <Assignees members={[who]} /> {who.id === me.id ? "Mine" : who.display_name}
                </>
              ) : (
                <>
                  <Icon name="user" className="size-3.5" /> Anyone
                </>
              )
            }
            items={[
              { key: "", label: "Anyone", selected: !assignee, onSelect: () => setAssignee("") },
              ...[...members]
                .sort((a, b) => (a.id === me.id ? -1 : b.id === me.id ? 1 : 0))
                .map((member) => ({
                  key: member.id,
                  label: member.id === me.id ? `${member.display_name} (you)` : member.display_name,
                  icon: <Assignees members={[member]} />,
                  selected: assignee === member.id,
                  onSelect: () => setAssignee(member.id),
                })),
            ]}
          />
          <Toggle on={onlyBlocked} onChange={setOnlyBlocked}>
            Blocked
          </Toggle>
          {!readOnly && (
            <Toggle on={showArchived} onChange={setShowArchived}>
              <Icon name="archive" className="size-3.5" /> Archived
            </Toggle>
          )}
          <span
            className="ml-auto inline-flex items-center gap-1.5 text-[11px] text-ink-soft"
            title={live ? "Changes from anyone, or Claude, appear as they happen" : "Not live: reload to catch up"}
          >
            <span className={`size-1.5 rounded-full ${error ? "bg-red-500" : live ? "bg-emerald-500" : "bg-amber-500"}`} aria-hidden />
            {error ? "Offline" : live ? "Live" : "Not live"}
          </span>
        </div>

        {readOnly && (
          <p className="rounded-lg border border-dashed border-line px-4 py-2.5 text-xs text-ink-soft">
            This project is archived: its tasks are read-only, and nothing new can be added.
            {isAdmin(me) ? " Unarchive it from Project settings." : " An admin can unarchive it."}
          </p>
        )}
        {error && <p className="rounded-lg border border-red-500/30 bg-red-500/8 px-4 py-2 text-xs text-red-500">{error}</p>}
        {notice && (
          <p className="flex items-start justify-between gap-3 rounded-lg border border-orange-500/40 bg-orange-500/8 px-4 py-2 text-xs text-ink">
            <span>{notice} The change was made anyway.</span>
            <button onClick={() => setNotice(null)} aria-label="Dismiss" className="text-ink-soft hover:text-ink">
              ×
            </button>
          </p>
        )}
        {total > tasks.length && (
          <p className="rounded-lg border border-amber-500/40 bg-amber-500/8 px-4 py-2 text-xs text-ink">
            Showing the first {TASK_PAGE} of {total} tasks. Narrow the filters or search to see the rest.
          </p>
        )}
      </div>

      <div className="flex-1 px-4 pb-10 sm:px-8">
        {loading ? (
          <p className="py-10 text-center text-sm text-ink-soft">Loading…</p>
        ) : view === "kanban" ? (
          <KanbanBoard
            tasks={tasks}
            timezone={me.timezone}
            flashing={flashing}
            readOnly={readOnly}
            selected={openTask}
            onSetStatus={(task, status) => void change(task, { status })}
            onOpen={open}
          />
        ) : tasks.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-line py-14 text-center text-sm text-ink-soft">
            {activeQuery
              ? `Nothing matches “${activeQuery}”.`
              : filter === "closed"
                ? "Nothing Done or Cancelled yet."
                : "No open tasks here."}
            {!readOnly && !activeQuery && filter !== "closed" && (
              <button onClick={onNewTask} className={buttonStyles.secondary}>
                <Icon name="plus" className="size-3.5" /> New task
              </button>
            )}
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            {grouped(tasks, Boolean(activeQuery)).map((group) => (
              <section
                key={group.status ?? "matches"}
                aria-label={group.status ? STATUS_LABELS[group.status] : "Matches"}
              >
                <h2 className="flex items-center gap-2 rounded-t-lg border border-b-0 border-line bg-surface-muted px-3 py-1.5 text-xs font-medium text-ink">
                  {group.status ? (
                    <>
                      <StatusIcon status={group.status} />
                      {STATUS_LABELS[group.status]}
                    </>
                  ) : (
                    "Best matches first"
                  )}
                  <span className="tabular-nums text-ink-soft">{group.tasks.length}</span>
                </h2>
                <ul className="overflow-visible rounded-b-lg border border-line bg-surface">
                  {group.tasks.map((task) => (
                    <TaskRow
                      key={task.id}
                      task={task}
                      timezone={me.timezone}
                      readOnly={readOnly}
                      flashing={flashing.has(task.id)}
                      selected={openTask === task.identifier}
                      onOpen={() => open(task)}
                      onSetStatus={(status) => void change(task, { status })}
                      onSetPriority={(priority) => void change(task, { priority })}
                    />
                  ))}
                </ul>
              </section>
            ))}
          </div>
        )}
      </div>

      {settingsOpen && (
        <Dialog title="Project settings" onClose={() => setSettingsOpen(false)}>
          <ProjectSettings
            project={project}
            onChanged={async (next) => {
              await onProjectsChanged();
              setSettingsOpen(false);
              if (next.key !== project.key) go({ project: next.key });
            }}
            onDeleted={async () => {
              await onProjectsChanged();
              go({ page: "projects" });
            }}
            onClose={() => setSettingsOpen(false)}
          />
        </Dialog>
      )}
    </div>
  );
}
