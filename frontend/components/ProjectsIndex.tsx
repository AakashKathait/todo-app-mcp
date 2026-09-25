"use client";

import { useState } from "react";
import { Icon } from "./icons";
import Insights from "./Insights";
import Markdown from "./Markdown";
import { buttonStyles, Dialog, inputStyles } from "./ui";
import { ApiError } from "@/lib/api";
import { navigate } from "@/lib/route";
import type { Project, ProjectCreate, TaskStats } from "@/lib/types";

/** "Q4 launch plan" → "QLP": a starting point the person can edit. */
function suggestKey(name: string): string {
  const words = name.toUpperCase().match(/[A-Z]+/g) ?? [];
  const initials = words.length > 1 ? words.map((word) => word[0]).join("") : (words[0] ?? "");
  return initials.slice(0, 5);
}

/** A new Project: a name, a 2–5 letter key (suggested from the name) and an optional description. */
export function NewProjectDialog({
  onCreate,
  onClose,
}: {
  onCreate: (payload: ProjectCreate) => Promise<void>;
  onClose: () => void;
}) {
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
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't create the project.");
      setBusy(false);
    }
  }

  return (
    <Dialog title="New project" onClose={onClose}>
      <form onSubmit={submit} className="flex flex-col gap-3">
        <label className="flex flex-col gap-1">
          <span className="text-xs text-ink-soft">Name</span>
          <input
            autoFocus
            value={name}
            onChange={(event) => {
              setName(event.target.value);
              if (!keyEdited) setKey(suggestKey(event.target.value));
            }}
            placeholder="e.g. Q4 launch"
            className={inputStyles}
          />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-xs text-ink-soft">Key</span>
          <input
            value={key}
            onChange={(event) => {
              setKey(event.target.value.toUpperCase());
              setKeyEdited(true);
            }}
            placeholder="QL"
            maxLength={5}
            className={`${inputStyles} w-28 font-mono uppercase`}
          />
          <span className="text-[11px] text-ink-soft">
            2–5 letters. Every task in the project is numbered under it: {key || "KEY"}-1, {key || "KEY"}-2, …
          </span>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-xs text-ink-soft">Description (optional, Markdown)</span>
          <textarea
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            rows={3}
            className={`${inputStyles} resize-y`}
          />
        </label>
        {error && <p className="text-xs text-red-500">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={buttonStyles.ghost}>
            Cancel
          </button>
          <button type="submit" disabled={busy || !name.trim()} className={buttonStyles.primary}>
            {busy ? "Creating…" : "Create project"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function ProjectCard({ project, archived = false }: { project: Project; archived?: boolean }) {
  return (
    <li
      className={`relative flex h-full flex-col gap-2 rounded-xl border p-4 transition focus-within:border-accent hover:border-accent/60 hover:shadow-sm ${
        archived ? "border-dashed border-line text-ink-soft" : "border-line bg-surface"
      }`}
    >
      <span className="flex items-center gap-2">
        <span className="rounded-md bg-surface-muted px-1.5 py-0.5 font-mono text-[11px] text-ink-soft ring-1 ring-line">
          {project.key}
        </span>
        {/* The name is the button; it stretches over the whole card. */}
        <button
          onClick={() => navigate({ project: project.key })}
          className="truncate text-left text-sm font-medium text-ink outline-none after:absolute after:inset-0 after:rounded-xl"
        >
          {project.name}
        </button>
        {archived && <span className="ml-auto text-[10px] uppercase tracking-wide">Archived</span>}
      </span>
      {project.description ? (
        // Clicks go through to the stretched button, except on links, which
        // sit above it and open themselves rather than the Project.
        <Markdown className="pointer-events-none line-clamp-2 text-xs text-ink-soft [&_a]:pointer-events-auto [&_a]:relative">{project.description}</Markdown>
      ) : (
        <span className="text-xs text-ink-soft">No description.</span>
      )}
    </li>
  );
}

/** Every Project in the Workspace, and how the work is going overall. */
export default function ProjectsIndex({
  projects,
  archived,
  stats,
  onNewProject,
}: {
  projects: Project[] | null;
  archived: Project[];
  stats: TaskStats | null;
  onNewProject: () => void;
}) {
  const [showArchived, setShowArchived] = useState(false);
  return (
    <div className="flex min-h-full flex-col">
      <header className="flex flex-wrap items-end gap-3 border-b border-line px-4 py-5 sm:px-8">
        <div className="min-w-0 flex-1">
          <h1 className="text-xl font-semibold tracking-tight">Projects</h1>
          <p className="mt-0.5 text-sm text-ink-soft">Everything the workspace is working on.</p>
        </div>
        <button onClick={onNewProject} className={buttonStyles.primary}>
          <Icon name="plus" className="size-3.5" /> New project
        </button>
      </header>

      <div className="flex flex-col gap-6 px-4 py-5 sm:px-8">
        <Insights stats={stats} startOpen />

        {!projects ? (
          <p className="py-10 text-center text-sm text-ink-soft">Loading…</p>
        ) : projects.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-line py-14 text-center text-sm text-ink-soft">
            No projects yet. Every task lives in one, so start with a project.
            <button onClick={onNewProject} className={buttonStyles.secondary}>
              <Icon name="plus" className="size-3.5" /> New project
            </button>
          </div>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {projects.map((project) => (
              <ProjectCard key={project.id} project={project} />
            ))}
          </ul>
        )}

        {archived.length > 0 && (
          <section className="flex flex-col gap-3">
            <button
              onClick={() => setShowArchived((shown) => !shown)}
              aria-expanded={showArchived}
              className="self-start text-xs text-ink-soft hover:text-ink"
            >
              {showArchived ? "Hide" : "Show"} {archived.length} archived {archived.length === 1 ? "project" : "projects"}
            </button>
            {showArchived && (
              <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {archived.map((project) => (
                  <ProjectCard key={project.id} project={project} archived />
                ))}
              </ul>
            )}
          </section>
        )}
      </div>
    </div>
  );
}
