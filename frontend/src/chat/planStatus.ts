export type PlanBuildStatus = "open" | "building" | "built";

export type PlanTodo = {
  id?: string;
  content: string;
  status?: string;
};

export type PlanRecord = {
  planUri?: string;
  name?: string;
  overview?: string;
  status: PlanBuildStatus;
  todos?: PlanTodo[];
};

export function normalizePlanTodos(raw: unknown): PlanTodo[] | undefined {
  if (!Array.isArray(raw) || raw.length === 0) return undefined;
  const todos: PlanTodo[] = [];
  for (const item of raw) {
    if (typeof item === "string" && item.trim()) {
      todos.push({ content: item.trim() });
      continue;
    }
    if (!item || typeof item !== "object") continue;
    const record = item as Record<string, unknown>;
    const content = record.content ?? record.title ?? record.text;
    if (typeof content !== "string" || !content.trim()) continue;
    const todo: PlanTodo = { content: content.trim() };
    if (typeof record.id === "string" && record.id.trim()) todo.id = record.id.trim();
    if (typeof record.status === "string" && record.status.trim()) {
      todo.status = record.status.trim();
    }
    todos.push(todo);
  }
  return todos.length ? todos : undefined;
}

export function upsertPlanRecord(
  store: Record<string, PlanRecord>,
  key: string,
  patch: Partial<PlanRecord>,
): Record<string, PlanRecord> {
  const previous = store[key] || { status: "open" as const };
  return {
    ...store,
    [key]: {
      ...previous,
      ...patch,
      status: patch.status || previous.status || "open",
    },
  };
}

export function planEventKey(event: { planUri?: string; id?: string; name?: string }): string | undefined {
  if (typeof event.planUri === "string" && event.planUri.trim()) return event.planUri.trim();
  if (typeof event.id === "string" && event.id.trim()) return `inline:${event.id.trim()}`;
  if (typeof event.name === "string" && event.name.trim()) return `name:${event.name.trim()}`;
  return undefined;
}
