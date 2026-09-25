"use client";

import { useCallback, useEffect, useState } from "react";
import Markdown from "./Markdown";
import MentionTextarea from "./MentionTextarea";
import { api, ApiError } from "@/lib/api";
import { subscribeToChanges } from "@/lib/live";
import { PRIORITY_LABELS, STATUS_LABELS } from "@/lib/labels";
import type { ActivityEntry, Comment, Member, TaskPriority, TaskStatus } from "@/lib/types";

const FIELD_NAMES: Record<string, string> = {
  title: "title",
  description: "description",
  status: "status",
  priority: "priority",
  due_date: "due date",
  tags: "tags",
  assignees: "assignees",
};

function show(field: string | null, value: unknown): string {
  if (Array.isArray(value)) {
    if (field === "assignees") return value.length ? value.join(", ") : "nobody";
    return value.length ? value.map((tag) => `#${tag}`).join(" ") : "no tags";
  }
  if (value === null || value === undefined || value === "") return "nothing";
  if (field === "status") return STATUS_LABELS[value as TaskStatus] ?? String(value);
  if (field === "priority") return PRIORITY_LABELS[value as TaskPriority] ?? String(value);
  if (typeof value === "string") {
    const text = value.replaceAll("_", " ");
    return `“${text.length > 60 ? `${text.slice(0, 57)}…` : text}”`;
  }
  return String(value);
}

/** "marked it blocked by OPS-7" / "removed the Dependency on OPS-7", and the same for "blocks". */
function describeDependencies(entry: ActivityEntry): string {
  const before = new Set(entry.before as string[]);
  const after = new Set(entry.after as string[]);
  const added = [...after].filter((id) => !before.has(id));
  const removed = [...before].filter((id) => !after.has(id));
  const verb = entry.field === "blocked_by" ? "blocked by" : "blocking";
  if (added.length) return `marked this as ${verb} ${added.join(", ")}`;
  return `removed the Dependency: no longer ${verb} ${removed.join(", ")}`;
}

function describe(entry: ActivityEntry): string {
  if (entry.kind === "created") return "created this task";
  if (entry.kind === "commented") return entry.comment?.deleted_at ? "deleted a comment" : "commented";
  if (entry.field === "archived") return entry.after ? "archived this task" : "unarchived this task";
  if (entry.field === "project") return `moved this task from ${entry.before} to ${entry.after}`;
  if (entry.field === "identifier") return `changed the project key: ${entry.before} is now ${entry.after}`;
  if (entry.field === "project_archived") return entry.after ? "archived the project" : "unarchived the project";
  if (entry.field === "parent") {
    if (!entry.after) return `made this a top-level task (it was a subtask of ${entry.before})`;
    return `made this a subtask of ${entry.after}`;
  }
  if (entry.field === "blocked_by" || entry.field === "blocks") return describeDependencies(entry);
  if (entry.field === "checklist") return "changed the checklist";
  const field = FIELD_NAMES[entry.field ?? ""] ?? entry.field;
  if (entry.field === "description") return "edited the description";
  return `changed ${field} from ${show(entry.field, entry.before)} to ${show(entry.field, entry.after)}`;
}

function when(iso: string): string {
  const minutes = Math.round((Date.now() - Date.parse(iso)) / 60_000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return new Date(iso).toLocaleDateString();
}

const box =
  "w-full rounded-md border border-line bg-surface-muted px-2 py-1.5 text-xs text-ink outline-none focus:border-accent";

/** Before and after of a Description edit, on request: they can be long. */
function DescriptionChange({ before, after }: { before: unknown; after: unknown }) {
  const text = (value: unknown) => (typeof value === "string" && value ? value : null);
  return (
    <details className="mt-1">
      <summary className="cursor-pointer text-[10px] text-ink-soft hover:text-ink">Show before and after</summary>
      <div className="mt-1 grid gap-1.5 sm:grid-cols-2">
        {(["Before", "After"] as const).map((label, index) => {
          const value = text(index === 0 ? before : after);
          return (
            <div key={label} className="rounded border border-line bg-surface px-2 py-1.5">
              <p className="mb-1 text-[10px] uppercase tracking-wide text-ink-soft">{label}</p>
              {value ? <Markdown className="text-ink-soft">{value}</Markdown> : <em>(empty)</em>}
            </div>
          );
        })}
      </div>
    </details>
  );
}

function CommentBody({
  comment,
  mine,
  members,
  onChanged,
}: {
  comment: Comment;
  mine: boolean;
  members: Member[];
  onChanged: () => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(comment.body ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (comment.deleted_at) return <p className="mt-0.5 italic text-ink-soft">Comment deleted</p>;

  async function act(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setEditing(false);
      await onChanged();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't change the comment.");
    } finally {
      setBusy(false);
    }
  }

  if (editing) {
    return (
      <div className="mt-1 flex flex-col gap-1">
        <MentionTextarea value={draft} onChange={setDraft} members={members} rows={3} className={box} />
        <div className="flex gap-2">
          <button
            disabled={busy || !draft.trim()}
            onClick={() => act(() => api.editComment(comment.id, draft.trim()))}
            className="rounded bg-accent px-2 py-0.5 text-[11px] text-on-accent disabled:opacity-40"
          >
            Save
          </button>
          <button onClick={() => setEditing(false)} className="text-[11px] text-ink-soft hover:text-ink">
            Cancel
          </button>
        </div>
        {error && <p className="text-danger">{error}</p>}
      </div>
    );
  }

  return (
    <div className="mt-1 rounded-md border border-line bg-surface px-2 py-1.5 text-ink">
      <Markdown members={members}>{comment.body ?? ""}</Markdown>
      <div className="mt-1 flex items-center gap-2 text-[10px] text-ink-soft">
        {comment.edited_at && <span title={new Date(comment.edited_at).toLocaleString()}>(edited)</span>}
        {mine && (
          <>
            <button
              onClick={() => {
                setDraft(comment.body ?? "");
                setEditing(true);
              }}
              className="hover:text-ink"
            >
              Edit
            </button>
            <button
              disabled={busy}
              onClick={() => act(() => api.deleteComment(comment.id))}
              className="hover:text-danger"
            >
              Delete
            </button>
          </>
        )}
      </div>
      {error && <p className="text-danger">{error}</p>}
    </div>
  );
}

/**
 * A Task's Activity, newest first, with its Comments. Refetches when the Task
 * changes here (`version`) or anyone changes it anywhere (the live channel).
 */
export default function ActivityList({
  taskId,
  version,
  meId,
  readOnly = false,
  highlight = null,
  members = [],
}: {
  taskId: string;
  version: string;
  meId: string;
  /** In an Archived Project: no new Comments, and none edited. */
  readOnly?: boolean;
  /** An entry to pick out, when a Notification links here. */
  highlight?: string | null;
  /** Who can be Mentioned (and whose Mentions show as links): the active Members. */
  members?: Member[];
}) {
  const [entries, setEntries] = useState<ActivityEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [posting, setPosting] = useState(false);

  const load = useCallback(async () => {
    try {
      setEntries(await api.taskActivity(taskId));
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't load activity.");
    }
  }, [taskId]);

  useEffect(() => {
    void load();
  }, [load, version]);

  // A Notification's entry sits below everything else in the panel: bring it into view.
  const loaded = entries !== null;
  useEffect(() => {
    if (loaded && highlight) document.getElementById(`activity-${highlight}`)?.scrollIntoView({ block: "center" });
  }, [loaded, highlight]);

  // A Comment doesn't change the Task itself, so listen for this Task directly.
  useEffect(
    () => subscribeToChanges(({ taskIds }) => taskIds.includes(taskId) && void load()),
    [load, taskId],
  );

  async function post(event: React.FormEvent) {
    event.preventDefault();
    if (!draft.trim() || posting) return;
    setPosting(true);
    try {
      await api.addComment(taskId, draft.trim());
      setDraft("");
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Couldn't post the comment.");
    } finally {
      setPosting(false);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      {!readOnly && <form onSubmit={post} className="flex flex-col gap-1">
        <MentionTextarea
          value={draft}
          onChange={setDraft}
          members={members}
          onKeyDown={(event) => {
            if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) void post(event);
          }}
          placeholder="Add a comment (Markdown; @ to mention someone)…"
          rows={2}
          aria-label="Add a comment"
          className={box}
        />
        {draft.trim() && (
          <button
            type="submit"
            disabled={posting}
            className="self-start rounded bg-accent px-2.5 py-1 text-[11px] font-medium text-on-accent disabled:opacity-40"
          >
            {posting ? "Posting…" : "Comment"}
          </button>
        )}
      </form>}

      {error && <p className="text-[11px] text-danger">{error}</p>}
      {!entries && !error && <p className="text-[11px] text-ink-soft">Loading activity…</p>}

      {entries && (
        <ol className="flex flex-col gap-1.5 border-l border-line pl-3">
          {entries.map((entry) => (
            <li
              key={entry.id}
              id={`activity-${entry.id}`}
              className={`text-[11px] leading-relaxed text-ink-soft ${
                entry.id === highlight ? "-ml-1.5 rounded bg-accent/10 px-1.5 py-1" : ""
              }`}
            >
              <span className="text-ink">
                {entry.actor.display_name}
                {entry.actor.deactivated_at && " (deactivated)"}
              </span>{" "}
              {describe(entry)}
              {entry.source === "claude" && (
                <span className="ml-1 rounded bg-accent/12 px-1 py-px text-[10px] text-accent">via Claude</span>
              )}
              <span className="ml-1.5">· {when(entry.last_merged_at)}</span>
              {entry.field === "description" && <DescriptionChange before={entry.before} after={entry.after} />}
              {entry.comment && (
                <CommentBody
                  comment={entry.comment}
                  members={members}
                  mine={!readOnly && entry.comment.author_id === meId}
                  onChanged={load}
                />
              )}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
