export interface Frontmatter {
  attrs: Record<string, string>;
  tools: Record<string, boolean>;
  body: string;
}

export function parseFrontmatter(raw: string): Frontmatter {
  const attrs: Record<string, string> = {};
  const tools: Record<string, boolean> = {};
  const match = raw.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?/);
  if (!match) return { attrs, tools, body: raw };

  const header = match[1] ?? "";
  let inTools = false;
  for (const line of header.split("\n")) {
    if (/^\s*$/.test(line)) continue;
    const top = line.match(/^([A-Za-z0-9_-]+):\s*(.*)$/);
    if (top && !/^\s/.test(line)) {
      const key = top[1]!;
      const value = (top[2] ?? "").trim();
      inTools = key === "tools" && value === "";
      if (key !== "tools" && value) attrs[key] = value.replace(/^["']|["']$/g, "");
      continue;
    }
    const nested = line.match(/^\s+([A-Za-z0-9_-]+):\s*(true|false)?\s*$/);
    if (inTools && nested) {
      tools[nested[1]!] = nested[2] !== "false";
    }
  }
  return { attrs, tools, body: raw.slice(match[0].length) };
}
