"use client";

import { useState } from "react";
import Assignees from "./Assignees";
import { StatusBadge } from "./TaskBadges";
import { api, ApiError } from "@/lib/api";
import { closedCount, STATUS_LABELS } from "@/lib/labels";
import { navigate } from "@/lib/route";
import type { ChecklistChange, ChecklistItem, DependencySummary, Task } from "@/lib/types";

const input =
  "min-w-0 flex-1 rounded-md border border-line bg-surface-muted px-2 py-1 text-xs text-ink outline-none focus:border-accent";
const small = "rounded px-1.5 py-0.5 text-[11px] text-ink-soft hover:bg-surface-muted hover:text-ink disabled:opacity-40";

function Heading({ children }: { children: React.ReactNode }) {
  return <h3 className="text-[10px] font-medium uppercase tracking-wide text-ink-soft">{children}</h3>;
}

/** A link to another Task, wherever it lives. */
function TaskLink({ task }: { task: { identifier: string; project_key: string; title: string } }) {
  return (
    <button
      onClick={() => navigate({ project: task.project_key, task: task.identifier })}
      className="min-w-0 truncate text-left hover:underline"
      title={task.title}
    >
      <span className="font-mono text-[11px] text-ink-soft">{task.identifier}</span> {task.title}
    </button>
  );
}

/** One line of the Checklist: tick it, rename it, move it, Promote it, or remove it. */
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
    <li className="group/item flex items-center gap-2">
      <input
        type="checkbox"
        checked={item.checked}
        disabled={readOnly}
        onChange={() => onChange({ op: item.checked ? "uncheck" : "check", id: item.id })}
        aria-label={`${item.checked ? "Uncheck" : "Check"} ${item.text}`}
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
              setText(item.text);
              setEditing(false);
            }
          }}
          aria-label="Checklist item"
          className={input}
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
          <button disabled={first} onClick={() => onChange({ op: "move", id: item.id, position: item.position - 1 })} aria-label={`Move ${item.text} up`} className={small}>
            ↑
          </button>
          <button disabled={last} onClick={() => onChange({ op: "move", id: item.id, position: item.position + 1 })} aria-label={`Move ${item.text} down`} className={small}>
            ↓
          </button>
          {canPromote && (
            <button onClick={onPromote} title="Turn this into a Subtask" className={small}>
              Promote
            </button>
          )}
          <button onClick={() => onChange({ op: "remove", id: item.id })} aria-label={`Remove ${item.text}`} className={small}>
            ×
          </button>
        </span>
      )}
    </li>
  );
}

function DependencyList({
  label,
  tasks,
  readOnly,
  onRemove,
}: {
  label: string;
  tasks: DependencySummary[];
  readOnly: boolean;
  onRemove?: (task: DependencySummary) => void;
}) {
  if (tasks.length === 0) return null;
  return (
    <div className="flex flex-col gap-1">
      <span className="text-[11px] text-ink-soft">{label}</span>
      <ul className="flex flex-col gap-1">
        {tasks.map((task) => (
          <li key={task.id} className="flex items-center gap-2">
            <TaskLink task={task} />
            <span className={`shrink-0 text-[10px] ${task.blocks_now ? "text-amber-600 dark:text-amber-400" : "text-ink-soft"}`}>
              {task.archived ? "Archived" : STATUS_LABELS[task.status]}
            </span>
            {onRemove && !readOnly && (
              <button onClick={() => onRemove(task)} aria-label={`Remove the Dependency on ${task.identifier}`} className={small}>
                ×
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * A Task's Subtasks, Checklist and Dependencies, each changed through the API
 * and refreshed by `onChanged`. A refusal (e.g. a loop of Dependencies) is shown
 * here, next to what was tried.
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
  const [subtaskTitle, setSubtaskTitle] = useState("");
  const [itemText, setItemText] = useState("");
  const [blocker, setBlocker] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function act(action: () => Promise<unknown>, after?: () => void) {
    setBusy(true);
    setError(null);
    try {
      await action();
      after?.();
      await onChanged();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  const changeChecklist = (change: ChecklistChange) => act(() => api.setChecklist(task.id, [change]));
  const isSubtask = task.parent !== null;
  const checked = task.checklist.filter((item) => item.checked).length;

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-line bg-surface-muted/50 p-3 text-xs">
      {task.parent && (
        <p className="text-ink-soft">
          Subtask of <TaskLink task={task.parent} />
        </p>
      )}

      {!isSubtask && (
        <section className="flex flex-col gap-1.5">
          <Heading>
            Subtasks{" "}
            {task.subtasks.length > 0 &&
              `· ${closedCount(task.subtasks)}/${task.subtasks.length} closed`}
          </Heading>
          <ul className="flex flex-col gap-1">
            {task.subtasks.map((sub) => (
              <li key={sub.id} className={`flex items-center gap-2 ${sub.archived ? "opacity-60" : ""}`}>
                <span className="min-w-0 flex-1">
                  <TaskLink task={sub} />
                </span>
                <StatusBadge status={sub.status} />
                {sub.status === "done" && <span className="text-[10px] uppercase text-ink-soft">Done</span>}
                <Assignees members={sub.assignees} />
              </li>
            ))}
          </ul>
          {!readOnly && (
            <form
              onSubmit={(event) => {
                event.preventDefault();
                if (subtaskTitle.trim())
                  void act(() => api.createTask({ parent: task.id, title: subtaskTitle.trim() }), () => setSubtaskTitle(""));
              }}
              className="flex gap-2"
            >
              <input value={subtaskTitle} onChange={(e) => setSubtaskTitle(e.target.value)} placeholder="Add a subtask…" aria-label="New subtask" className={input} />
              <button disabled={busy || !subtaskTitle.trim()} className={small}>
                Add
              </button>
            </form>
          )}
        </section>
      )}

      <section className="flex flex-col gap-1.5">
        <Heading>Checklist {task.checklist.length > 0 && `· ${checked}/${task.checklist.length}`}</Heading>
        <ul className="flex flex-col gap-1">
          {task.checklist.map((item, index) => (
            <ChecklistRow
              key={`${item.id}:${item.text}`}
              item={item}
              first={index === 0}
              last={index === task.checklist.length - 1}
              readOnly={readOnly}
              canPromote={!isSubtask}
              onChange={(change) => void changeChecklist(change)}
              onPromote={() => void act(() => api.promoteChecklistItem(item.id))}
            />
          ))}
        </ul>
        {!readOnly && (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (itemText.trim()) void act(() => api.setChecklist(task.id, [{ op: "add", text: itemText.trim() }]), () => setItemText(""));
            }}
            className="flex gap-2"
          >
            <input value={itemText} onChange={(e) => setItemText(e.target.value)} placeholder="Add a checklist item…" aria-label="New checklist item" className={input} />
            <button disabled={busy || !itemText.trim()} className={small}>
              Add
            </button>
          </form>
        )}
      </section>

      <section className="flex flex-col gap-1.5">
        <Heading>Dependencies</Heading>
        <DependencyList
          label="Blocked by"
          tasks={task.blockers}
          readOnly={readOnly}
          onRemove={(other) => void act(() => api.removeDependency(task.id, other.id))}
        />
        <DependencyList label="Blocks" tasks={task.blocking} readOnly={readOnly} />
        {!readOnly && (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (blocker.trim()) void act(() => api.addDependency(task.id, blocker.trim()), () => setBlocker(""));
            }}
            className="flex gap-2"
          >
            <input
              value={blocker}
              onChange={(e) => setBlocker(e.target.value)}
              placeholder="Blocked by… (e.g. OPS-7)"
              aria-label="Add a blocker by its identifier"
              className={`${input} font-mono`}
            />
            <button disabled={busy || !blocker.trim()} className={small}>
              Add
            </button>
          </form>
        )}
      </section>

      {error && <p className="text-red-500">{error}</p>}
    </div>
  );
}
