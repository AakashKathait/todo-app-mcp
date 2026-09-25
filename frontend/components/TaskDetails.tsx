"use client";

import { useState } from "react";
import Assignees from "./Assignees";
import { Icon, StatusIcon } from "./icons";
import { api, ApiError } from "@/lib/api";
import { closedCount, STATUS_LABELS } from "@/lib/labels";
import { navigate } from "@/lib/route";
import type { ChecklistChange, ChecklistItem, DependencySummary, Task, TaskStatus } from "@/lib/types";

const tool = "rounded px-1.5 py-0.5 text-[11px] text-ink-soft hover:bg-surface-muted hover:text-ink disabled:opacity-30";

function Section({ title, count, children }: { title: string; count?: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-1">
      <h3 className="flex items-center gap-2 text-xs font-medium text-ink-soft">
        {title}
        {count && <span className="tabular-nums">{count}</span>}
      </h3>
      {children}
    </section>
  );
}

/** A borderless "add" line at the end of a list: type, then Enter. */
function AddLine({
  placeholder,
  label,
  busy,
  mono = false,
  onAdd,
}: {
  placeholder: string;
  label: string;
  busy: boolean;
  mono?: boolean;
  onAdd: (text: string) => Promise<boolean>;
}) {
  const [text, setText] = useState("");
  return (
    <form
      onSubmit={async (event) => {
        event.preventDefault();
        if (text.trim() && (await onAdd(text.trim()))) setText("");
      }}
      className="flex items-center gap-2 rounded-md px-1.5 py-1 text-sm hover:bg-surface-muted focus-within:bg-surface-muted"
    >
      <Icon name="plus" className="size-3.5 text-ink-soft" />
      <input
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder={placeholder}
        aria-label={label}
        disabled={busy}
        className={`min-w-0 flex-1 bg-transparent text-sm text-ink outline-none placeholder:text-ink-soft ${mono ? "font-mono text-xs" : ""}`}
      />
    </form>
  );
}

/** A related Task on one line: its Status, identifier and title. Clicking opens it. */
function TaskLine({
  task,
  status,
  children,
}: {
  task: { identifier: string; project_key: string; title: string; archived?: boolean };
  status: TaskStatus;
  children?: React.ReactNode;
}) {
  return (
    <li className={`group/line flex items-center gap-2 rounded-md px-1.5 py-1 text-sm hover:bg-surface-muted ${task.archived ? "opacity-60" : ""}`}>
      <StatusIcon status={status} />
      <button
        onClick={() => navigate({ project: task.project_key, task: task.identifier })}
        className="flex min-w-0 flex-1 items-center gap-2 text-left"
        title={`${STATUS_LABELS[status]}${task.archived ? " (archived)" : ""}`}
      >
        <span className="shrink-0 font-mono text-[11px] text-ink-soft">{task.identifier}</span>
        <span className="truncate text-ink">{task.title}</span>
      </button>
      {children}
    </li>
  );
}

/** One Checklist item: tick it, rename it, move it, Promote it, or remove it. */
function ChecklistRow({
  item,
  first,
  last,
  readOnly,
  canPromote,
  onChange,
  onPromote,
}: {
  item: ChecklistItem;
  first: boolean;
  last: boolean;
  readOnly: boolean;
  canPromote: boolean;
  onChange: (change: ChecklistChange) => void;
  onPromote: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(item.text);

  const save = () => {
    setEditing(false);
    if (text.trim() && text.trim() !== item.text) onChange({ op: "edit", id: item.id, text: text.trim() });
    else setText(item.text);
  };

  return (
    <li className="group/item flex items-center gap-2 rounded-md px-1.5 py-1 text-sm hover:bg-surface-muted">
      <input
        type="checkbox"
        checked={item.checked}
        disabled={readOnly}
        onChange={() => onChange({ op: item.checked ? "uncheck" : "check", id: item.id })}
        aria-label={`${item.checked ? "Uncheck" : "Check"} ${item.text}`}
        className="size-3.5 accent-[var(--color-accent)]"
      />
      {editing ? (
        <input
          autoFocus
          value={text}
          onChange={(event) => setText(event.target.value)}
          onBlur={save}
          onKeyDown={(event) => {
            if (event.key === "Enter") save();
            if (event.key === "Escape") {
              event.preventDefault();
              setText(item.text);
              setEditing(false);
            }
          }}
          aria-label="Checklist item"
          className="min-w-0 flex-1 bg-transparent text-sm text-ink outline-none"
        />
      ) : (
        <button
          onClick={() => !readOnly && setEditing(true)}
          className={`min-w-0 flex-1 truncate text-left ${item.checked ? "text-ink-soft line-through" : "text-ink"}`}
        >
          {item.text}
        </button>
      )}
      {!readOnly && (
        <span className="flex shrink-0 gap-0.5 opacity-0 transition group-hover/item:opacity-100 focus-within:opacity-100">
          <button disabled={first} onClick={() => onChange({ op: "move", id: item.id, position: item.position - 1 })} aria-label={`Move ${item.text} up`} className={tool}>
            ↑
          </button>
          <button disabled={last} onClick={() => onChange({ op: "move", id: item.id, position: item.position + 1 })} aria-label={`Move ${item.text} down`} className={tool}>
            ↓
          </button>
          {canPromote && (
            <button onClick={onPromote} title="Promote: turn this into a Subtask" className={tool}>
              Promote
            </button>
          )}
          <button onClick={() => onChange({ op: "remove", id: item.id })} aria-label={`Remove ${item.text}`} className={tool}>
            ×
          </button>
        </span>
      )}
    </li>
  );
}

function DependencyLines({
  tasks,
  readOnly,
  onRemove,
}: {
  tasks: DependencySummary[];
  readOnly: boolean;
  onRemove?: (task: DependencySummary) => void;
}) {
  return (
    <ul className="flex flex-col">
      {tasks.map((task) => (
        <TaskLine key={task.id} task={task} status={task.status}>
          {task.blocks_now && <span className="shrink-0 text-[11px] text-orange-600 dark:text-orange-400">open</span>}
          {onRemove && !readOnly && (
            <button
              onClick={() => onRemove(task)}
              aria-label={`Remove the Dependency on ${task.identifier}`}
              className={`${tool} opacity-0 group-hover/line:opacity-100 focus:opacity-100`}
            >
              ×
            </button>
          )}
        </TaskLine>
      ))}
    </ul>
  );
}

/**
 * A Task's Subtasks, Checklist and Dependencies, each changed through the API
 * and refreshed by `onChanged`. A refusal (e.g. a loop of Dependencies) is shown
 * right here, next to what was tried.
 */
export default function TaskDetails({
  task,
  readOnly,
  onChanged,
}: {
  task: Task;
  /** In an Archived Project: shown, never changed. */
  readOnly: boolean;
  onChanged: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function act(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onChanged();
      return true;
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  const changeChecklist = (change: ChecklistChange) => void act(() => api.setChecklist(task.id, [change]));
  const isSubtask = task.parent !== null;
  const checked = task.checklist.filter((item) => item.checked).length;
  const showDependencies = !readOnly || task.blockers.length > 0 || task.blocking.length > 0;

  return (
    <div className="flex flex-col gap-5">
      {!isSubtask && (task.subtasks.length > 0 || !readOnly) && (
        <Section title="Subtasks" count={task.subtasks.length ? `${closedCount(task.subtasks)}/${task.subtasks.length}` : undefined}>
          <ul className="flex flex-col">
            {task.subtasks.map((sub) => (
              <TaskLine key={sub.id} task={sub} status={sub.status}>
                <Assignees members={sub.assignees} />
              </TaskLine>
            ))}
          </ul>
          {!readOnly && (
            <AddLine
              placeholder="Add a subtask…"
              label="New subtask"
              busy={busy}
              onAdd={(title) => act(() => api.createTask({ parent: task.id, title }))}
            />
          )}
        </Section>
      )}

      {(task.checklist.length > 0 || !readOnly) && (
        <Section title="Checklist" count={task.checklist.length ? `${checked}/${task.checklist.length}` : undefined}>
          {task.checklist.length > 0 && (
            <div className="mx-1.5 mb-1 h-1 overflow-hidden rounded-full bg-surface-muted" aria-hidden>
              <div className="h-full rounded-full bg-accent transition-all" style={{ width: `${(checked / task.checklist.length) * 100}%` }} />
            </div>
          )}
          <ul className="flex flex-col">
            {task.checklist.map((item, index) => (
              <ChecklistRow
                key={`${item.id}:${item.text}`}
                item={item}
                first={index === 0}
                last={index === task.checklist.length - 1}
                readOnly={readOnly}
                canPromote={!isSubtask}
                onChange={changeChecklist}
                onPromote={() => void act(() => api.promoteChecklistItem(item.id))}
              />
            ))}
          </ul>
          {!readOnly && (
            <AddLine
              placeholder="Add a checklist item…"
              label="New checklist item"
              busy={busy}
              onAdd={(text) => act(() => api.setChecklist(task.id, [{ op: "add", text }]))}
            />
          )}
        </Section>
      )}

      {showDependencies && (
        <Section title="Dependencies">
          {task.blockers.length > 0 && (
            <>
              <p className="px-1.5 pt-1 text-[11px] text-ink-soft">
                Blocked by {task.blocked && <span className="text-orange-600 dark:text-orange-400">· Blocked now</span>}
              </p>
              <DependencyLines
                tasks={task.blockers}
                readOnly={readOnly}
                onRemove={(other) => void act(() => api.removeDependency(task.id, other.id))}
              />
            </>
          )}
          {task.blocking.length > 0 && (
            <>
              <p className="px-1.5 pt-1 text-[11px] text-ink-soft">Blocks</p>
              <DependencyLines tasks={task.blocking} readOnly={readOnly} />
            </>
          )}
          {!readOnly && (
            <AddLine
              placeholder="Blocked by… (an identifier, e.g. OPS-7)"
              label="Add a blocker by its identifier"
              busy={busy}
              mono
              onAdd={(ref) => act(() => api.addDependency(task.id, ref))}
            />
          )}
        </Section>
      )}

      {error && <p className="text-xs text-red-500">{error}</p>}
    </div>
  );
}
