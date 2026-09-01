"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import NewTodoForm from "./NewTodoForm";
import StatsBar from "./StatsBar";
import TodoItem from "./TodoItem";
import { api, API_BASE, ApiError } from "@/lib/api";
import type { Todo, TodoCreate, TodoStats, TodoStatus, TodoUpdate } from "@/lib/types";

const POLL_MS = 3000;
const FLASH_MS = 1600;
const SEARCH_DEBOUNCE_MS = 250;

type Filter = "all" | "open" | "done";

const FILTERS: { key: Filter; label: string }[] = [
  { key: "open", label: "Open" },
  { key: "done", label: "Done" },
  { key: "all", label: "All" },
];

/** `id:updated_at` per todo — cheap way to spot writes that came from elsewhere. */
function snapshot(todos: Todo[]): Map<string, string> {
  return new Map(todos.map((todo) => [todo.id, todo.updated_at]));
}

export default function TodoBoard() {
  const [todos, setTodos] = useState<Todo[]>([]);
  const [stats, setStats] = useState<TodoStats | null>(null);
  const [filter, setFilter] = useState<Filter>("open");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [flashing, setFlashing] = useState<Set<string>>(new Set());
  const [lastSync, setLastSync] = useState<Date | null>(null);
  const [query, setQuery] = useState("");
  const [activeQuery, setActiveQuery] = useState("");

  const previous = useRef<Map<string, string> | null>(null);
  // The poll runs on an interval and would otherwise close over a stale query.
  const queryRef = useRef("");
  const flashTimers = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map());

  const markFlashing = useCallback((ids: string[]) => {
    if (ids.length === 0) return;

    setFlashing((current) => new Set([...current, ...ids]));

    for (const id of ids) {
      clearTimeout(flashTimers.current.get(id));
      flashTimers.current.set(
        id,
        setTimeout(() => {
          setFlashing((current) => {
            const next = new Set(current);
            next.delete(id);
            return next;
          });
          flashTimers.current.delete(id);
        }, FLASH_MS),
      );
    }
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => setActiveQuery(query.trim()), SEARCH_DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    queryRef.current = activeQuery;
  }, [activeQuery]);

  /**
   * `silent` is set for refreshes that follow our own edits — the change is
   * already on screen, so highlighting it would be noise. A poll that finds a
   * change is by definition someone else's write: the MCP connector.
   */
  const refresh = useCallback(
    async ({ silent = false } = {}) => {
      try {
        const search = queryRef.current;
        const [nextTodos, nextStats] = await Promise.all([
          api.listTodos(search ? { search } : {}),
          api.stats(),
        ]);

        if (!silent && previous.current) {
          const before = previous.current;
          const changed = nextTodos
            .filter((todo) => before.get(todo.id) !== todo.updated_at)
            .map((todo) => todo.id);
          markFlashing(changed);
        }

        previous.current = snapshot(nextTodos);
        setTodos(nextTodos);
        setStats(nextStats);
        setError(null);
        setLastSync(new Date());
      } catch (caught) {
        setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
      } finally {
        setLoading(false);
      }
    },
    [markFlashing],
  );

  // Initial load, and every time the search term settles. Silent, because a
  // different result set isn't a change anyone made — it's a different question.
  useEffect(() => {
    void refresh({ silent: true });
  }, [activeQuery, refresh]);

  useEffect(() => {
    const timer = setInterval(() => void refresh(), POLL_MS);
    const timers = flashTimers.current;

    return () => {
      clearInterval(timer);
      timers.forEach(clearTimeout);
      timers.clear();
    };
  }, [refresh]);

  async function mutate(action: () => Promise<unknown>) {
    try {
      await action();
      await refresh({ silent: true });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
      await refresh({ silent: true });
    }
  }

  const createTodo = (payload: TodoCreate) => mutate(() => api.createTodo(payload));

  const setStatus = (todo: Todo, status: TodoStatus) => {
    // Paint the change immediately; the refresh right after settles the truth.
    setTodos((current) => current.map((item) => (item.id === todo.id ? { ...item, status } : item)));
    void mutate(() => api.updateTodo(todo.id, { status }));
  };

  /**
   * Unlike the other mutations this one rethrows: TodoEditor closes itself only
   * on success, so a failed save leaves the form open with the user's text in
   * it rather than discarding the edit and flashing an error.
   */
  const saveTodo = async (todo: Todo, patch: TodoUpdate) => {
    try {
      await api.updateTodo(todo.id, patch);
      setError(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Something went wrong.");
      throw caught;
    } finally {
      await refresh({ silent: true });
    }
  };

  const deleteTodo = (todo: Todo) => {
    setTodos((current) => current.filter((item) => item.id !== todo.id));
    void mutate(() => api.deleteTodo(todo.id));
  };

  const visible = todos.filter((todo) =>
    filter === "all" ? true : filter === "done" ? todo.status === "done" : todo.status !== "done",
  );

  return (
    <div className="flex flex-col gap-4">
      <header className="flex items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Todos</h1>
          <p className="mt-0.5 text-xs text-ink-soft">
            Editable here or from Claude — this page polls every {POLL_MS / 1000}s, and anything
            changed elsewhere lights up.
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-1.5 text-[11px] text-ink-soft">
          <span
            className={`size-1.5 rounded-full ${error ? "bg-red-500" : "bg-emerald-500"}`}
            aria-hidden
          />
          {error ? "offline" : lastSync ? `synced ${lastSync.toLocaleTimeString()}` : "connecting…"}
        </div>
      </header>

      <StatsBar stats={stats} />
      <NewTodoForm onCreate={createTodo} />

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/8 px-4 py-2.5 text-xs text-red-500">
          {error}
          {error.includes("reach the API") && (
            <span className="block text-ink-soft">
              Expected at <code>{API_BASE}</code> — start it with <code>backend/run.sh</code>.
            </span>
          )}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[12rem] flex-1">
          <svg
            viewBox="0 0 16 16"
            aria-hidden
            className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-ink-soft"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
          >
            <circle cx="7" cy="7" r="4.5" />
            <path d="m10.5 10.5 3 3" strokeLinecap="round" />
          </svg>
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => event.key === "Escape" && setQuery("")}
            placeholder="Search titles and tags…"
            aria-label="Search todos"
            className="w-full rounded-lg border border-line bg-surface py-1.5 pl-9 pr-8 text-xs text-ink outline-none placeholder:text-ink-soft focus:border-accent"
          />
          {query && (
            <button
              onClick={() => setQuery("")}
              aria-label="Clear search"
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded px-1 text-sm leading-none text-ink-soft hover:text-ink"
            >
              ×
            </button>
          )}
        </div>

        <div className="flex items-center gap-1">
          {FILTERS.map(({ key, label }) => (
            <button
              key={key}
              onClick={() => setFilter(key)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                filter === key ? "bg-surface text-ink shadow-sm" : "text-ink-soft hover:text-ink"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {activeQuery && !loading && (
        <p className="-mt-1 text-[11px] text-ink-soft">
          {visible.length === 0
            ? `No matches for “${activeQuery}”.`
            : `${visible.length} ${visible.length === 1 ? "match" : "matches"} for “${activeQuery}”, best first.`}
        </p>
      )}

      {loading ? (
        <p className="py-10 text-center text-sm text-ink-soft">Loading…</p>
      ) : visible.length === 0 ? (
        <p className="rounded-xl border border-dashed border-line py-10 text-center text-sm text-ink-soft">
          {activeQuery
            ? `Nothing matches “${activeQuery}”${filter !== "all" ? ` in ${filter} todos` : ""}.`
            : filter === "done"
              ? "Nothing completed yet."
              : "All clear. Ask Claude to add something."}
        </p>
      ) : (
        <ul className="flex flex-col gap-2">
          {visible.map((todo) => (
            <TodoItem
              key={todo.id}
              todo={todo}
              flashing={flashing.has(todo.id)}
              onToggleStatus={setStatus}
              onDelete={deleteTodo}
              onSave={saveTodo}
            />
          ))}
        </ul>
      )}
    </div>
  );
}
