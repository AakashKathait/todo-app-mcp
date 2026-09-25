"use client";

import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Project, ProjectUpdate } from "@/lib/types";

const field =
  "rounded-md border border-line bg-surface-muted px-2 py-1.5 text-xs text-ink outline-none focus:border-accent";

/**
 * Admins only (the API refuses anyone else): rename, re-key, archive or delete
 * a Project. None of this is possible through Claude.
 */
export default function ProjectSettings({
  project,
  onChanged,
  onDeleted,
  onClose,
}: {
  project: Project;
  /** After a save: the Project as it now is (its key may have changed). */
  onChanged: (project: Project) => void;
  onDeleted: () => void;
  onClose: () => void;
}) {
  const [name, setName] = useState(project.name);
  const [key, setKey] = useState(project.key);
  const [description, setDescription] = useState(project.description ?? "");
  const [confirmKey, setConfirmKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function act(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  const save = (event: React.FormEvent) => {
    event.preventDefault();
    const patch: ProjectUpdate = {};
    if (name.trim() !== project.name) patch.name = name.trim();
    if (key.trim().toUpperCase() !== project.key) patch.key = key.trim();
    if (description.trim() !== (project.description ?? "")) patch.description = description.trim() || null;
    if (Object.keys(patch).length === 0) return onClose();
    void act(async () => onChanged(await api.updateProject(project.id, patch)));
  };

  const archived = project.archived_at !== null;
  const rekeying = key.trim().toUpperCase() !== project.key;

  return (
    <section className="flex flex-col gap-3 rounded-xl border border-line bg-surface p-4 text-xs">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-medium">Project settings</h2>
        <button onClick={onClose} className="text-ink-soft hover:text-ink">
          Close
        </button>
      </div>

      <form onSubmit={save} className="flex flex-col gap-2">
        <div className="flex flex-wrap gap-2">
          <input value={name} onChange={(e) => setName(e.target.value)} aria-label="Project name" className={`${field} flex-1`} />
          <input
            value={key}
            onChange={(e) => setKey(e.target.value.toUpperCase())}
            aria-label="Project key"
            maxLength={5}
            className={`${field} w-20 font-mono uppercase`}
          />
        </div>
        {rekeying && (
          <p className="text-ink-soft">
            Every task gets a new identifier ({project.key}-1 becomes {key.trim().toUpperCase() || "…"}-1), and its
            current one stays as an Identifier alias that still works, in links and for Claude.
          </p>
        )}
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Description (Markdown)"
          rows={3}
          className={`${field} resize-y`}
        />
        <button
          type="submit"
          disabled={busy || !name.trim()}
          className="self-start rounded-lg bg-accent px-3 py-1.5 font-medium text-white disabled:opacity-40"
        >
          Save
        </button>
      </form>

      <div className="flex flex-col gap-1.5 border-t border-line pt-3">
        <p className="text-ink-soft">
          {archived
            ? "Archived: hidden from normal views, and its tasks are read-only."
            : "Archiving hides the project and its tasks, and makes them read-only. Nothing is lost."}
        </p>
        <button
          disabled={busy}
          onClick={() =>
            act(async () => onChanged(await (archived ? api.unarchiveProject(project.id) : api.archiveProject(project.id))))
          }
          className="self-start rounded-lg border border-line px-3 py-1.5 hover:border-accent"
        >
          {archived ? "Unarchive project" : "Archive project"}
        </button>
      </div>

      <div className="flex flex-col gap-1.5 border-t border-line pt-3">
        <p className="text-ink-soft">
          Deleting removes the project and every task in it, with their Activity and Comments, for good. Type{" "}
          <code className="font-mono">{project.key}</code> to confirm.
        </p>
        <div className="flex gap-2">
          <input
            value={confirmKey}
            onChange={(e) => setConfirmKey(e.target.value.toUpperCase())}
            aria-label="Type the project key to confirm"
            className={`${field} w-24 font-mono`}
          />
          <button
            disabled={busy || confirmKey !== project.key}
            onClick={() =>
              act(async () => {
                await api.deleteProject(project.id);
                onDeleted();
              })
            }
            className="rounded-lg border border-red-500/40 px-3 py-1.5 text-red-500 hover:bg-red-500/10 disabled:opacity-40"
          >
            Delete permanently
          </button>
        </div>
      </div>

      {error && <p className="text-red-500">{error}</p>}
    </section>
  );
}
