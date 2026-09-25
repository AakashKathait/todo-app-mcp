import { supabase } from "./supabase";
import type {
  ActivityEntry,
  Comment,
  Invitation,
  JoinRequest,
  Member,
  MemberRole,
  MyTasks,
  ProfileUpdate,
  Project,
  ProjectCreate,
  ProjectUpdate,
  Notification,
  Task,
  TaskCreate,
  TaskUpdated,
  ChecklistChange,
  TaskStats,
  TaskUpdate,
} from "./types";

/**
 * Same-origin in production: on Vercel the frontend and the FastAPI backend are
 * two services behind one domain, so "/api/tasks" resolves without CORS. In dev
 * they are separate ports. Set NEXT_PUBLIC_API_URL to override either default.
 */
const BASE =
  process.env.NEXT_PUBLIC_API_URL ??
  (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** The signed-in session's access token; supabase-js refreshes it as needed. */
async function accessToken(): Promise<string | null> {
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await send(path, init);
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

/** The raw response, for the rare caller that needs a header; failures still throw ApiError. */
async function send(path: string, init?: RequestInit): Promise<Response> {
  const token = await accessToken();
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init?.headers ?? {}),
      },
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      `Can't reach the API at ${BASE || "this site"}. Is the backend running?`,
      0,
    );
  }

  if (!response.ok) {
    // FastAPI puts the useful part in `detail`, which is a string for our
    // HTTPExceptions and an array for validation failures.
    let detail = response.statusText;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") {
        detail = body.detail;
      } else if (Array.isArray(body.detail) && body.detail[0]?.msg) {
        detail = body.detail[0].msg;
      }
    } catch {
      /* keep statusText */
    }
    throw new ApiError(detail, response.status);
  }

  return response;
}

/** The most Tasks one list asks for; the API's own cap. */
export const TASK_PAGE = 200;

export const api = {
  join: (payload: JoinRequest) =>
    request<Member>("/api/me/join", { method: "POST", body: JSON.stringify(payload) }),
  updateMe: (payload: ProfileUpdate) =>
    request<Member>("/api/me", { method: "PATCH", body: JSON.stringify(payload) }),
  /** `active` for just those who can act and be assigned. */
  listMembers: ({ active = false } = {}) => request<Member[]>(`/api/members${active ? "?active=true" : ""}`),
  setRole: (id: string, role: MemberRole) =>
    request<Member>(`/api/members/${id}`, { method: "PATCH", body: JSON.stringify({ role }) }),
  deactivate: (id: string) => request<Member>(`/api/members/${id}/deactivate`, { method: "POST" }),
  pendingInvitations: () => request<Invitation[]>("/api/invitations"),
  invite: (email: string) =>
    request<Invitation>("/api/invitations", { method: "POST", body: JSON.stringify({ email }) }),
  revokeInvitation: (id: string) => request<void>(`/api/invitations/${id}`, { method: "DELETE" }),
  /** `archived` for the Archived Projects instead. */
  listProjects: ({ archived = false } = {}) =>
    request<Project[]>(`/api/projects${archived ? "?archived=true" : ""}`),
  updateProject: (ref: string, payload: ProjectUpdate) =>
    request<Project>(`/api/projects/${encodeURIComponent(ref)}`, { method: "PATCH", body: JSON.stringify(payload) }),
  archiveProject: (ref: string) => request<Project>(`/api/projects/${encodeURIComponent(ref)}/archive`, { method: "POST" }),
  unarchiveProject: (ref: string) =>
    request<Project>(`/api/projects/${encodeURIComponent(ref)}/unarchive`, { method: "POST" }),
  deleteProject: (ref: string) => request<void>(`/api/projects/${encodeURIComponent(ref)}`, { method: "DELETE" }),
  createProject: (payload: ProjectCreate) =>
    request<Project>("/api/projects", { method: "POST", body: JSON.stringify(payload) }),
  /** Up to TASK_PAGE Tasks, and how many match in all. */
  listTasks: async (params: Record<string, string> = {}) => {
    const query = new URLSearchParams({ limit: String(TASK_PAGE), ...params }).toString();
    const response = await send(`/api/tasks?${query}`);
    const tasks = (await response.json()) as Task[];
    return { tasks, total: Number(response.headers.get("X-Total-Count") ?? tasks.length) };
  },
  /** For the whole Workspace, or one Project (key or id). */
  stats: (project?: string) =>
    request<TaskStats>(`/api/tasks/stats${project ? `?project=${encodeURIComponent(project)}` : ""}`),
  myTasks: () => request<MyTasks>("/api/me/tasks"),
  getTask: (ref: string) => request<Task>(`/api/tasks/${encodeURIComponent(ref)}`),
  taskActivity: (id: string) => request<ActivityEntry[]>(`/api/tasks/${id}/activity`),
  addComment: (taskId: string, body: string) =>
    request<Comment>(`/api/tasks/${taskId}/comments`, { method: "POST", body: JSON.stringify({ body }) }),
  editComment: (id: string, body: string) =>
    request<Comment>(`/api/comments/${id}`, { method: "PATCH", body: JSON.stringify({ body }) }),
  deleteComment: (id: string) => request<void>(`/api/comments/${id}`, { method: "DELETE" }),
  createTask: (payload: TaskCreate) =>
    request<Task>("/api/tasks", { method: "POST", body: JSON.stringify(payload) }),
  updateTask: (id: string, payload: TaskUpdate) =>
    request<TaskUpdated>(`/api/tasks/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  /** Several changes, applied in order, all or none. */
  setChecklist: (taskId: string, changes: ChecklistChange[]) =>
    request<Task>(`/api/tasks/${taskId}/checklist`, { method: "POST", body: JSON.stringify({ changes }) }),
  /** Turn a Checklist item into a Subtask; returns the Subtask. */
  promoteChecklistItem: (itemId: string) => request<Task>(`/api/tasks/checklist/${itemId}/promote`, { method: "POST" }),
  addDependency: (taskId: string, blockedBy: string) =>
    request<Task>(`/api/tasks/${taskId}/blockers`, { method: "POST", body: JSON.stringify({ blocked_by: blockedBy }) }),
  removeDependency: (taskId: string, blockerId: string) =>
    request<Task>(`/api/tasks/${taskId}/blockers/${blockerId}`, { method: "DELETE" }),
  archiveTask: (id: string) => request<Task>(`/api/tasks/${id}/archive`, { method: "POST" }),
  unarchiveTask: (id: string) => request<Task>(`/api/tasks/${id}/unarchive`, { method: "POST" }),
  deleteTask: (id: string) => request<void>(`/api/tasks/${id}`, { method: "DELETE" }),
  listNotifications: ({ unread = false } = {}) =>
    request<Notification[]>(`/api/notifications${unread ? "?unread=true" : ""}`),
  unreadCount: () => request<{ unread: number }>("/api/notifications/unread-count"),
  /** No ids marks them all read. Returns the new unread count. */
  markRead: (ids?: string[]) =>
    request<{ unread: number }>("/api/notifications/read", { method: "POST", body: JSON.stringify({ ids: ids ?? null }) }),
};

export { BASE as API_BASE };
