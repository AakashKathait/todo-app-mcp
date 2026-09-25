export type TaskStatus = "backlog" | "todo" | "in_progress" | "in_review" | "done" | "cancelled";
export type TaskPriority = "none" | "low" | "medium" | "high" | "urgent";

export interface Project {
  id: string;
  name: string;
  key: string;
  description: string | null;
  created_at: string;
  archived_at: string | null;
}

export interface ProjectCreate {
  name: string;
  key: string;
  description?: string | null;
}

/** Admins only. Only the fields given change; a new key renumbers every Task under it. */
export interface ProjectUpdate {
  name?: string;
  key?: string;
  description?: string | null;
}

/** The front door a change came through. */
export type Source = "web" | "claude";

/** A Member as other records show them: an Actor, an Assignee. */
export interface MemberRef {
  id: string;
  display_name: string;
  deactivated_at: string | null;
}

/** Enough of a Task to show and link to it. */
export interface TaskSummary {
  id: string;
  identifier: string;
  project_id: string;
  project_key: string;
  title: string;
}

export interface SubtaskSummary extends TaskSummary {
  status: TaskStatus;
  priority: TaskPriority;
  assignees: MemberRef[];
  archived: boolean;
}

export interface DependencySummary extends TaskSummary {
  status: TaskStatus;
  archived: boolean;
  /** True while it's Open and not Archived, so what it blocks is Blocked. */
  blocks_now: boolean;
}

export interface ChecklistItem {
  id: string;
  text: string;
  checked: boolean;
  /** 0 for the first item. */
  position: number;
}

/** One change to a Checklist; a list of them applies all or none. */
export type ChecklistChange =
  | { op: "add"; text: string; position?: number }
  | { op: "edit"; id: string; text: string }
  | { op: "check" | "uncheck" | "remove"; id: string }
  | { op: "move"; id: string; position: number };

export interface Task {
  id: string;
  /** The Task identifier, e.g. WEB-42. */
  identifier: string;
  project_id: string;
  project_key: string;
  title: string;
  /** Markdown. */
  description: string | null;
  /** Moves on with every Description change; send it back when editing the Description. */
  description_version: number;
  status: TaskStatus;
  priority: TaskPriority;
  due_date: string | null;
  tags: string[];
  assignees: MemberRef[];
  /** Set for a Subtask. */
  parent: TaskSummary | null;
  subtasks: SubtaskSummary[];
  /** True while at least one blocker is Open and not Archived. */
  blocked: boolean;
  /** Tasks this one is blocked by. */
  blockers: DependencySummary[];
  /** Tasks this one blocks. */
  blocking: DependencySummary[];
  checklist: ChecklistItem[];
  created_at: string;
  updated_at: string;
  completed_at: string | null;
  cancelled_at: string | null;
  /** When the Task itself was archived. */
  archived_at: string | null;
  /** True if the Task, or its Project, is archived. */
  archived: boolean;
}

export interface TaskStats {
  /** The Project these cover, or null for the whole Workspace. */
  project_key: string | null;
  total: number;
  open: number;
  by_status: Record<TaskStatus, number>;
  by_priority: Record<TaskPriority, number>;
  overdue: number;
  due_today: number;
  /** Open Tasks that are Blocked. */
  blocked: number;
  /** Done in the last seven days, today included; Cancelled never counts. */
  completed_last_7_days: number;
  /** Open and overdue work per Assignee, by name. */
  by_assignee: AssigneeLoad[];
  top_tags: Record<string, number>;
}

/** One Assignee's share of the Open work; a shared Task counts once for each of its Assignees. */
export interface AssigneeLoad {
  member: MemberRef;
  open: number;
  overdue: number;
}

/** A Member's My tasks: their Open work from every Project, by when it's due (in their timezone). */
export interface MyTasks {
  today: string;
  overdue: Task[];
  due_today: Task[];
  upcoming: Task[];
  no_date: Task[];
}

export interface TaskCreate {
  /** The Project's key or id. Required unless `parent` is given. */
  project?: string;
  /** Make it a Subtask of this Task (identifier or id). */
  parent?: string;
  title: string;
  description?: string | null;
  status?: TaskStatus;
  priority?: TaskPriority;
  due_date?: string | null;
  tags?: string[];
  /** Member ids. */
  assignees?: string[];
}

/** Only the fields given change. */
export interface TaskUpdate {
  /** Move to this Project (key or id). */
  project?: string;
  /** Make it a Subtask of this Task, or null for a top-level Task. */
  parent?: string | null;
  title?: string;
  description?: string | null;
  /** Required with `description`: the version the edit is based on. */
  description_version?: number;
  status?: TaskStatus;
  priority?: TaskPriority;
  due_date?: string | null;
  tags?: string[];
  /** Member ids: the complete new set. */
  assignees?: string[];
}

export type MemberRole = "admin" | "member";

export interface Member {
  id: string;
  email: string;
  display_name: string;
  role: MemberRole;
  timezone: string;
  created_at: string;
  deactivated_at: string | null;
}

export interface JoinRequest {
  display_name: string;
  timezone: string;
}

export type ProfileUpdate = Partial<Pick<Member, "display_name" | "timezone">>;

export interface Invitation {
  id: string;
  email: string;
  status: "pending" | "accepted" | "revoked";
  created_at: string;
}

export interface Comment {
  id: string;
  task_id: string;
  author_id: string;
  source: Source;
  /** Markdown; null once deleted. */
  body: string | null;
  created_at: string;
  edited_at: string | null;
  deleted_at: string | null;
}

export interface ActivityEntry {
  id: string;
  kind: "created" | "changed" | "commented";
  field: string | null;
  comment: Comment | null;
  before: unknown;
  after: unknown;
  actor: MemberRef;
  source: Source;
  created_at: string;
  last_merged_at: string;
}

export type NotificationKind = "assigned" | "commented" | "status_changed" | "mentioned" | "blocker_cleared";

/** A Task just changed, with anything worth a second look (e.g. a Blocked Task started). */
export interface TaskUpdated extends Task {
  warning: string | null;
}

export interface Notification {
  id: string;
  kind: NotificationKind;
  task: TaskSummary;
  /** The Activity entry that caused it. */
  activity: ActivityEntry;
  created_at: string;
  read_at: string | null;
}
