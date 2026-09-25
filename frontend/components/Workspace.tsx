"use client";

import { useCallback, useEffect, useState } from "react";
import StatsBar from "./StatsBar";
import Markdown from "./Markdown";
import MyTasks from "./MyTasks";
import ProjectTaskList from "./ProjectTaskList";
import { api, ApiError } from "@/lib/api";
import { subscribeToChanges } from "@/lib/live";
import { useRoute } from "@/lib/route";
import type { Member, Project, ProjectCreate, TaskStats } from "@/lib/types";

/** "Q4 launch plan" → "QLP": a starting point the person can edit. */
function suggestKey(name: string): string {
  const words = name.toUpperCase().match(/[A-Z]+/g) ?? [];
  const initials = words.length > 1 ? words.map((word) => word[0]).join("") : (words[0] ?? "");
  return initials.slice(0, 5);
}

function NewProjectForm({ onCreate }: { onCreate: (payload: ProjectCreate) => Promise<void> }) {
  const [name, setName] = useState("");
  const [key, setKey] = useState("");
  const [keyEdited, setKeyEdited] = useState(false);
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (busy || !name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await onCreate({ name: name.trim(), key: key.trim(), description: description.trim() || null });
      setName("");
      setKey("");
      setKeyEdited(false);
      setDescription("");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't create the project.");
    } finally {
      setBusy(false);
    }
  }

  const field =
    "rounded-md border border-line bg-surface-muted px-2 py-1.5 text-xs text-ink outline-none focus:border-accent";

  return (
    <form onSubmit={submit} className="flex flex-col gap-2 rounded-xl border border-line bg-surface p-3">
      <div className="flex flex-wrap gap-2">
        <input
          value={name}
          onChange={(event) => {
            setName(event.target.value);
            if (!keyEdited) setKey(suggestKey(event.target.value));
          }}
          placeholder="New project name"
          aria-label="Project name"
          className={`${field} min-w-[12rem] flex-1 text-sm`}
        />
        <input
          value={key}
          onChange={(event) => {
            setKey(event.target.value.toUpperCase());
            setKeyEdited(true);
          }}
          placeholder="KEY"
          aria-label="Project key"
          title="2–5 letters. Starts every Task identifier in the project, e.g. WEB-42."
          maxLength={5}
          className={`${field} w-20 font-mono uppercase`}
        />
        <button
          type="submit"
          disabled={busy || !name.trim()}
          className="rounded-lg bg-accent px-4 py-1.5 text-xs font-medium text-white transition disabled:opacity-40"
        >
          {busy ? "Creating…" : "Create"}
        </button>
      </div>
      {name && (
        <textarea
          value={description}
          onChange={(event) => setDescription(event.target.value)}
          placeholder="What is it for? (optional, Markdown)"
          rows={2}
          className={`${field} resize-y`}
        />
      )}
      {error && <p className="text-xs text-red-500">{error}</p>}
    </form>
  );
}

/**
 * The Workspace's pages: My tasks (the home page), the Project list, and
 * whichever Project is open. Every Member sees every Project; where they are
 * lives in the URL hash (see lib/route.ts).
 */
export default function Workspace({ me }: { me: Member }) {
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [archived, setArchived] = useState<Project[]>([]);
  const [showArchived, setShowArchived] = useState(false);
  const [stats, setStats] = useState<TaskStats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [route, go] = useRoute();
  const open = useCallback((key: string | null) => go(key ? { project: key } : { page: "projects" }), [go]);

  const load = useCallback(async () => {
    try {
      const [nextProjects, nextArchived, nextStats] = await Promise.all([
        api.listProjects(),
        api.listProjects({ archived: true }),
        api.stats(),
      ]);
      setProjects(nextProjects);
      setArchived(nextArchived);
      setStats(nextStats);
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't load the projects.");
    }
  }, []);

  useEffect(() => {
    void load();
    return subscribeToChanges(() => void load());
  }, [load]);

  // A link may name a Task by an Identifier alias (it moved, or its Project was
  // re-keyed since): follow it to where the Task is now. `unresolved` is the
  // link that named nothing at all.
  const [unresolved, setUnresolved] = useState<string | null>(null);
  useEffect(() => {
    if (!route.task || !projects) return;
    let cancelled = false;
    api
      .getTask(route.task)
      .then((task) => {
        if (cancelled) return;
        const home = [...projects, ...archived].find((project) => project.id === task.project_id);
        if (home && (home.key !== route.project || task.identifier !== route.task)) {
          go({ project: home.key, task: task.identifier, entry: route.entry });
        }
      })
      .catch(() => !cancelled && setUnresolved(route.task));
    return () => {
      cancelled = true;
    };
  }, [route.task, route.project, route.entry, projects, archived, go]);

  const createProject = async (payload: ProjectCreate) => {
    const project = await api.createProject(payload);
    await load();
    open(project.key);
  };

  if (route.page === "mine") return <MyTasks me={me} />;

  if (route.project) {
    const project = [...(projects ?? []), ...archived].find((candidate) => candidate.key === route.project);
    if (project) {
      return (
        <ProjectTaskList
          key={project.id}
          project={project}
          projects={projects ?? []}
          me={me}
          focus={route}
          go={go}
          onProjectsChanged={load}
        />
      );
    }
    // Wait for a Task link to be followed before saying the Project is gone.
    if (projects && (!route.task || unresolved === route.task)) {
      return (
        <div className="rounded-xl border border-dashed border-line py-10 text-center text-sm text-ink-soft">
          {route.task ? `Nothing is called ${route.task}.` : `No project has the key ${route.project}.`}{" "}
          <button onClick={() => open(null)} className="text-accent hover:underline">
            See all projects
          </button>
        </div>
      );
    }
    return <p className="py-10 text-center text-sm text-ink-soft">{route.task ? `Finding ${route.task}…` : "Loading…"}</p>;
  }

  return (
    <div className="flex flex-col gap-4">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Projects</h1>
        <p className="mt-0.5 text-xs text-ink-soft">Everything the workspace is working on.</p>
      </header>

      <StatsBar stats={stats} />

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/8 px-4 py-2.5 text-xs text-red-500">{error}</div>
      )}

      {!projects ? (
        <p className="py-10 text-center text-sm text-ink-soft">Loading…</p>
      ) : (
        <ul className="flex flex-col gap-2">
          {projects.map((project) => (
            <li
              key={project.id}
              className="rounded-xl border border-line bg-surface px-4 py-3 transition hover:border-accent/60"
            >
              {/* Only the name opens the Project: the description may hold links of its own. */}
              <button onClick={() => open(project.key)} className="flex w-full items-center gap-3 text-left">
                <span className="rounded bg-surface-muted px-1.5 py-0.5 font-mono text-[11px] text-ink-soft">
                  {project.key}
                </span>
                <span className="text-sm text-ink hover:underline">{project.name}</span>
              </button>
              {project.description && (
                <Markdown className="mt-1 line-clamp-2 text-xs text-ink-soft">{project.description}</Markdown>
              )}
            </li>
          ))}
          {projects.length === 0 && (
            <li className="rounded-xl border border-dashed border-line py-8 text-center text-sm text-ink-soft">
              No projects yet. Every Task lives in one, so start by creating a project.
            </li>
          )}
        </ul>
      )}

      <NewProjectForm onCreate={createProject} />

      {archived.length > 0 && (
        <section className="flex flex-col gap-2">
          <button
            onClick={() => setShowArchived((shown) => !shown)}
            aria-expanded={showArchived}
            className="self-start text-xs text-ink-soft hover:text-ink"
          >
            {showArchived ? "Hide" : "Show"} {archived.length} archived {archived.length === 1 ? "project" : "projects"}
          </button>
          {showArchived && (
            <ul className="flex flex-col gap-1.5">
              {archived.map((project) => (
                <li key={project.id}>
                  <button
                    onClick={() => open(project.key)}
                    className="flex w-full items-center gap-3 rounded-lg border border-dashed border-line px-4 py-2 text-left text-ink-soft hover:text-ink"
                  >
                    <span className="font-mono text-[11px]">{project.key}</span>
                    <span className="text-sm">{project.name}</span>
                    <span className="ml-auto text-[10px] uppercase tracking-wide">Archived</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}
