export type TodoStatus = "todo" | "in_progress" | "done";
export type TodoPriority = "low" | "medium" | "high";

export interface Todo {
  id: string;
  title: string;
  notes: string | null;
  status: TodoStatus;
  priority: TodoPriority;
  due_date: string | null;
  tags: string[];
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface TodoStats {
  total: number;
  todo: number;
  in_progress: number;
  done: number;
  overdue: number;
  due_today: number;
  by_priority: Record<string, number>;
  top_tags: Record<string, number>;
}

export interface TodoCreate {
  title: string;
  notes?: string | null;
  priority?: TodoPriority;
  due_date?: string | null;
  tags?: string[];
}

export type TodoUpdate = Partial<Omit<Todo, "id" | "created_at" | "updated_at" | "completed_at">>;
