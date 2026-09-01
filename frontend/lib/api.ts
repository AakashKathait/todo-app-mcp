import type { Todo, TodoCreate, TodoStats, TodoUpdate } from "./types";

/**
 * Same-origin in production: on Vercel the frontend and the FastAPI backend are
 * two services behind one domain, so "/api/todos" resolves without CORS. In dev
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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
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

  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export const api = {
  listTodos: (params: Record<string, string> = {}) => {
    const query = new URLSearchParams({ limit: "200", ...params }).toString();
    return request<Todo[]>(`/api/todos?${query}`);
  },
  stats: () => request<TodoStats>("/api/todos/stats"),
  createTodo: (payload: TodoCreate) =>
    request<Todo>("/api/todos", { method: "POST", body: JSON.stringify(payload) }),
  updateTodo: (id: string, payload: TodoUpdate) =>
    request<Todo>(`/api/todos/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteTodo: (id: string) => request<void>(`/api/todos/${id}`, { method: "DELETE" }),
};

export { BASE as API_BASE };
