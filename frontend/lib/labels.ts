import type { TaskPriority, TaskStatus } from "./types";

/** In the order a Task usually moves through them. */
export const STATUSES: TaskStatus[] = ["backlog", "todo", "in_progress", "in_review", "done", "cancelled"];

export const STATUS_LABELS: Record<TaskStatus, string> = {
  backlog: "Backlog",
  todo: "Todo",
  in_progress: "In progress",
  in_review: "In review",
  done: "Done",
  cancelled: "Cancelled",
};

/** Most urgent first. None means nobody has triaged it yet. */
export const PRIORITIES: TaskPriority[] = ["urgent", "high", "medium", "low", "none"];

export const PRIORITY_LABELS: Record<TaskPriority, string> = {
  urgent: "Urgent",
  high: "High",
  medium: "Medium",
  low: "Low",
  none: "No priority",
};

/** Done and Cancelled are Closed; everything else is Open. */
export function isClosed(status: TaskStatus): boolean {
  return status === "done" || status === "cancelled";
}

/** How many of these (a Task's Subtasks) are Closed. */
export function closedCount(tasks: { status: TaskStatus }[]): number {
  return tasks.filter((task) => isClosed(task.status)).length;
}
