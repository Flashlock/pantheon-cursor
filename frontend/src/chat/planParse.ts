export type PlanTodo = {
  id?: string;
  content: string;
  status?: string;
};

export type ParsedPlanFile = {
  sessionId?: string;
  name?: string;
  body: string;
  todos: PlanTodo[];
};

const SESSION_COMMENT =
  /<!--\s*([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\s*-->/;

export function isCursorPlanPath(path: string): boolean {
  const normalized = path.replace(/\\/g, "/");
  return normalized.toLowerCase().endsWith(".plan.md");
}

export function isOutsideWorkspacePlanPath(path: string): boolean {
  const normalized = path.replace(/\\/g, "/");
  return (
    isCursorPlanPath(normalized) &&
    (normalized.includes("/.cursor/plans/") ||
      /^[A-Za-z]:\//.test(normalized) ||
      normalized.startsWith("/"))
  );
}

export function parsePlanMarkdown(content: string): ParsedPlanFile {
  const sessionMatch = content.slice(0, 500).match(SESSION_COMMENT);
  const sessionId = sessionMatch?.[1];
  let rest = content.replace(/^(?:<!--[\s\S]*?-->\s*\n)+/, "");
  let body = rest;
  let name: string | undefined;
  const todos: PlanTodo[] = [];

  if (rest.startsWith("---\n") || rest.startsWith("---\r\n")) {
    const end = rest.indexOf("\n---", 4);
    if (end !== -1) {
      const front = rest.slice(4, end);
      body = rest.slice(end + 4).replace(/^\s*\n/, "");
      const nameMatch = front.match(/^name:\s*(.+)\s*$/m);
      if (nameMatch) name = nameMatch[1].trim().replace(/^["']|["']$/g, "");
      const todosBlock = front.match(/^todos:\s*\n([\s\S]*?)(?=^[A-Za-z0-9_]+:|\Z)/m);
      if (todosBlock) {
        let current: PlanTodo | null = null;
        for (const line of todosBlock[1].split("\n")) {
          const idLine = line.match(/^\s*-\s+id:\s*(.+)\s*$/);
          if (idLine) {
            if (current?.content) todos.push(current);
            current = { id: idLine[1].trim().replace(/^["']|["']$/g, ""), content: "" };
            continue;
          }
          const field = line.match(/^\s+(content|status):\s*(.+)\s*$/);
          if (field && current) {
            const value = field[2].trim().replace(/^["']|["']$/g, "");
            if (field[1] === "content") current.content = value;
            else current.status = value;
          }
        }
        if (current?.content) todos.push(current);
      }
    }
  }

  if (!name) {
    const heading = body.split("\n").find((line) => line.startsWith("# "));
    if (heading) name = heading.slice(2).trim();
  }

  return { sessionId, name, body: body.trim(), todos };
}
