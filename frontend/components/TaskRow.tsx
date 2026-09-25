"use client";

import Assignees from "./Assignees";
import { Icon, PriorityIcon, StatusIcon } from "./icons";
import { DueLabel } from "./DueLabel";
import { Menu } from "./ui";
import { closedCount, isClosed, PRIORITIES, PRIORITY_LABELS, STATUS_LABELS, STATUSES } from "@/lib/labels";
import type { Task, TaskPriority, TaskStatus } from "@/lib/types";

/** Change a Task's Status from wherever it's shown. */
export function StatusMenu({
  status,
  onChange,
  disabled = false,
  showLabel = false,
}: {
  status: TaskStatus;
  onChange: (status: TaskStatus) => void;
  disabled?: boolean;
  showLabel?: boolean;
}) {
  return (
    <Menu
      label={`Status: ${STATUS_LABELS[status]}`}
      disabled={disabled}
      triggerClassName={showLabel ? "px-2 py-1 text-sm" : "p-1"}
      trigger={
        <>
          <StatusIcon status={status} />
          {showLabel && <span>{STATUS_LABELS[status]}</span>}
        </>
      }
      items={STATUSES.map((value) => ({
        key: value,
        label: STATUS_LABELS[value],
        icon: <StatusIcon status={value} />,
        selected: value === status,
        onSelect: () => value !== status && onChange(value),
      }))}
    />
  );
}

/** Change a Task's Priority from wherever it's shown. */
export function PriorityMenu({
  priority,
  onChange,
  disabled = false,
  showLabel = false,
}: {
  priority: TaskPriority;
  onChange: (priority: TaskPriority) => void;
  disabled?: boolean;
  showLabel?: boolean;
}) {
  return (
    <Menu
      label={`Priority: ${PRIORITY_LABELS[priority]}`}
      disabled={disabled}
      triggerClassName={showLabel ? "px-2 py-1 text-sm" : "p-1"}
      trigger={
        <>
          <PriorityIcon priority={priority} />
          {showLabel && <span>{PRIORITY_LABELS[priority]}</span>}
        </>
      }
      items={PRIORITIES.map((value) => ({
        key: value,
        label: PRIORITY_LABELS[value],
        icon: <PriorityIcon priority={value} />,
        selected: value === priority,
        onSelect: () => value !== priority && onChange(value),
      }))}
    />
  );
}

/**
 * One Task on one line: Status and Priority (both changeable in place), its
 * identifier and title, then what matters at a glance on the right. Clicking
 * the row opens the Task.
 */
export default function TaskRow({
  task,
  timezone,
  onOpen,
  onSetStatus,
  onSetPriority,
  readOnly = false,
  flashing = false,
  selected = false,
  showProject = false,
}: {
  task: Task;
  timezone: string;
  onOpen: () => void;
  onSetStatus: (status: TaskStatus) => void;
  onSetPriority: (priority: TaskPriority) => void;
  readOnly?: boolean;
  flashing?: boolean;
  selected?: boolean;
  /** For lists that mix Projects (My tasks). */
  showProject?: boolean;
}) {
  const closed = isClosed(task.status);
  return (
    <li
      onClick={onOpen}
      onKeyDown={(event) => event.key === "Enter" && event.target === event.currentTarget && onOpen()}
      tabIndex={0}
      aria-current={selected ? "true" : undefined}
      className={`group flex cursor-pointer items-center gap-2 border-b border-line px-3 py-2 text-sm outline-none transition last:border-b-0 hover:bg-surface-muted focus-visible:bg-surface-muted ${
        selected ? "bg-accent/8" : ""
      } ${flashing ? "flash" : ""} ${task.archived ? "opacity-60" : ""}`}
    >
      <PriorityMenu priority={task.priority} onChange={onSetPriority} disabled={readOnly} />
      <span className="hidden w-14 shrink-0 font-mono text-[11px] text-ink-soft sm:inline">{task.identifier}</span>
      <StatusMenu status={task.status} onChange={onSetStatus} disabled={readOnly} />
      <span className={`min-w-0 truncate ${closed ? "text-ink-soft" : "text-ink"}`}>{task.title}</span>
      {task.parent && (
        <span className="hidden shrink-0 text-xs text-ink-soft sm:inline" title={task.parent.title}>
          ↳ {task.parent.identifier}
        </span>
      )}

      <span className="ml-auto flex shrink-0 items-center gap-2.5 pl-2">
        {task.blocked && (
          <span className="rounded bg-orange-500/15 px-1.5 py-0.5 text-[10px] font-medium text-orange-700 dark:text-orange-300">
            Blocked
          </span>
        )}
        {task.subtasks.length > 0 && (
          <span className="hidden items-center gap-1 text-xs text-ink-soft sm:inline-flex" title="Subtasks closed">
            <StatusIcon status={closedCount(task.subtasks) === task.subtasks.length ? "done" : "in_progress"} className="size-3" />
            {closedCount(task.subtasks)}/{task.subtasks.length}
          </span>
        )}
        {task.checklist.length > 0 && (
          <span className="hidden text-xs text-ink-soft sm:inline" title="Checklist items checked">
            ☑ {task.checklist.filter((item) => item.checked).length}/{task.checklist.length}
          </span>
        )}
        {task.tags.slice(0, 2).map((tag) => (
          <span key={tag} className="hidden rounded-full border border-line px-2 py-0.5 text-[11px] text-ink-soft md:inline">
            {tag}
          </span>
        ))}
        {showProject && <span className="hidden font-mono text-[11px] text-ink-soft sm:inline">{task.project_key}</span>}
        {task.due_date && !closed && <DueLabel due={task.due_date} timezone={timezone} />}
        {task.archived_at && <Icon name="archive" className="size-3.5 text-ink-soft" />}
        <Assignees members={task.assignees} />
      </span>
    </li>
  );
}
