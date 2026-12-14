import { promises as fs } from "node:fs";
import path from "node:path";
import { PROGRAMS_DIR, RESULTS_DIR, safeSlug } from "./root";
import { fileExists, listDir, readJson, readText, writeTextAtomic } from "./json";
import type { Program } from "@/types";
import type { ProgramCreateInput, ProgramUpdateInput } from "@/lib/schemas";

interface WebMeta {
  status: "active" | "paused" | "archived";
  createdAt: string;
  updatedAt: string;
}

const META_KEYS = new Set([
  "program",
  "platform",
  "authorized",
  "authorization_reference",
  "rps",
  "concurrency",
  "max_requests_per_minute",
  "max_rpm",
  "max_retries",
  "timeout",
]);

function parseMeta(text: string): Record<string, string> {
  const meta: Record<string, string> = {};
  for (const line of text.split("\n")) {
    const m = line.match(/^\s*([A-Za-z][A-Za-z0-9_ -]{1,40})\s*[:=]\s*(.+?)\s*$/);
    if (!m || !m[1] || !m[2]) continue;
    const key = m[1].trim().toLowerCase().replace(/[ -]/g, "_");
    if (META_KEYS.has(key)) meta[key] = m[2].trim().replace(/^[`"']|[`"']$/g, "");
  }
  return meta;
}

function parseBullets(text: string, section: "in" | "out" | "rules"): string[] {
  const out: string[] = [];
  let current = section === "out" ? "other" : "in";
  for (const line of text.split("\n")) {
    const heading = line.match(/^\s{0,3}#{1,6}\s+(.+)$/);
    if (heading && heading[1]) {
      const h = heading[1].toLowerCase();
      if (/out.of.scope|excluded|prohibited|not in scope/.test(h)) current = "out";
      else if (/in.scope|allowed|targets|assets/.test(h)) current = "in";
      else if (/forbidden|prohibited/.test(h)) current = "rules";
      else current = "other";
      continue;
    }
    const bullet = line.match(/^\s*[-*+]\s+(.+)$/);
    if (!bullet || !bullet[1]) continue;
    if (section === "rules" ? current !== "rules" : current !== section) continue;
    const value = bullet[1].trim().replace(/\s+#.*$/, "").replace(/^`|`$/g, "");
    if (value) out.push(value);
  }
  return out;
}

function descriptionFrom(text: string): string {
  const m = text.match(/##\s*Description\s*\n([\s\S]*?)(?:\n##\s|\n#\s|$)/i);
  return (m?.[1] ?? "").trim();
}

function bool(value: string | undefined): boolean {
  return ["1", "true", "yes", "y", "authorized", "approved"].includes((value ?? "").toLowerCase());
}

async function readProgram(slug: string): Promise<Program | null> {
  const dir = path.join(PROGRAMS_DIR, slug);
  const scopeJsonPath = path.join(dir, "scope.json");
  const programMd = await readText(path.join(dir, "program.md"));
  const scopeMd = await readText(path.join(dir, "scope.md"));
  const outMd = await readText(path.join(dir, "out_of_scope.md"));
  const rulesMd = await readText(path.join(dir, "rules.md"));
  const web = await readJson<WebMeta>(path.join(dir, "web.json"), {
    status: "active",
    createdAt: new Date(0).toISOString(),
    updatedAt: new Date(0).toISOString(),
  });

  if (!programMd && !scopeMd && !(await fileExists(scopeJsonPath))) return null;

  const scopeJson = await readJson<Record<string, unknown> | null>(scopeJsonPath, null);
  const meta = { ...parseMeta(programMd), ...parseMeta(scopeMd) };

  let inScope = parseBullets(scopeMd, "in");
  let outOfScope = [...parseBullets(scopeMd, "out"), ...parseBullets(outMd, "out")];
  let rules = [...parseBullets(rulesMd, "rules")];
  let authorized = bool(meta.authorized);
  let programName = meta.program || slug;
  let platform = meta.platform || "private";
  let rps = Number(meta.rps ?? 5) || 5;
  let concurrency = Number(meta.concurrency ?? 3) || 3;
  let maxRpm = Number(meta.max_requests_per_minute ?? meta.max_rpm ?? 120) || 120;
  let authorizationReference = meta.authorization_reference || "";

  if (scopeJson) {
    inScope = Array.isArray(scopeJson.in_scope) ? (scopeJson.in_scope as string[]) : inScope;
    outOfScope = Array.isArray(scopeJson.out_of_scope)
      ? (scopeJson.out_of_scope as string[])
      : outOfScope;
    rules = Array.isArray(scopeJson.rules) ? (scopeJson.rules as string[]) : rules;
    authorized = Boolean(scopeJson.authorized) || authorized;
    programName = (scopeJson.program as string) || programName;
    platform = (scopeJson.platform as string) || platform;
    authorizationReference =
      (scopeJson.authorization_reference as string) || authorizationReference;
    rps = Number(scopeJson.rps ?? rps);
    concurrency = Number(scopeJson.concurrency ?? concurrency);
    maxRpm = Number(scopeJson.max_requests_per_minute ?? maxRpm);
  }

  return {
    slug,
    name: programName,
    platform,
    description: descriptionFrom(programMd),
    authorized,
    authorizationReference,
    inScope: dedupe(inScope),
    outOfScope: dedupe(outOfScope),
    forbiddenActions: parseBullets(rulesMd, "rules"),
    rules: dedupe(rules),
    rps,
    concurrency,
    maxRequestsPerMinute: maxRpm,
    status: web.status ?? "active",
    createdAt: web.createdAt || new Date(0).toISOString(),
    updatedAt: web.updatedAt || new Date(0).toISOString(),
  };
}

function dedupe(items: string[]): string[] {
  return [...new Set(items.map((i) => i.trim()).filter(Boolean))];
}

export async function listPrograms(): Promise<Program[]> {
  const entries = await listDir(PROGRAMS_DIR);
  const out: Program[] = [];
  for (const entry of entries) {
    if (entry.startsWith(".")) continue;
    const stat = await fs.stat(path.join(PROGRAMS_DIR, entry)).catch(() => null);
    if (!stat?.isDirectory()) continue;
    const program = await readProgram(entry);
    if (program) out.push(program);
  }
  return out.sort((a, b) => a.name.localeCompare(b.name));
}

export async function getProgram(slug: string): Promise<Program | null> {
  return readProgram(safeSlug(slug));
}

function scopeJson(program: Program): Record<string, unknown> {
  return {
    program: program.name,
    platform: program.platform,
    authorized: program.authorized,
    authorization_reference: program.authorizationReference,
    in_scope: program.inScope,
    out_of_scope: program.outOfScope,
    rules: program.rules,
    forbidden_actions: program.forbiddenActions,
    rps: program.rps,
    concurrency: program.concurrency,
    max_requests_per_minute: program.maxRequestsPerMinute,
    notes: "Managed by VulnHunter Web. scope.json is authoritative for the engine.",
  };
}

function scopeMarkdown(program: Program): string {
  return `# Scope

## Authorization

authorized: ${program.authorized}
authorization_reference: "${program.authorizationReference.replace(/"/g, "'")}"
program: "${program.name.replace(/"/g, "'")}"
platform: "${program.platform.replace(/"/g, "'")}"

## Rate limits

rps: ${program.rps}
concurrency: ${program.concurrency}
max_requests_per_minute: ${program.maxRequestsPerMinute}
max_retries: 2
timeout: 15

## In scope

${program.inScope.map((s) => `- ${s}`).join("\n") || "- (none)"}

## Out of scope

${program.outOfScope.map((s) => `- ${s}`).join("\n") || "- (none)"}
`;
}

function programMarkdown(program: Program): string {
  return `# Program

program: "${program.name.replace(/"/g, "'")}"
platform: "${program.platform.replace(/"/g, "'")}"

## Description

${program.description || "No description provided."}

_Managed by VulnHunter Web._
`;
}

function outOfScopeMarkdown(program: Program): string {
  return `# Out of Scope

${program.outOfScope.map((s) => `- ${s}`).join("\n") || "- (none)"}
`;
}

function rulesMarkdown(program: Program): string {
  return `# Rules of Engagement

## Prohibited

${program.forbiddenActions.map((s) => `- ${s}`).join("\n") || "- Denial of service and destructive testing"}
${program.rules.map((s) => `- ${s}`).join("\n")}
`;
}

export async function createProgram(input: ProgramCreateInput): Promise<Program> {
  const slug = safeSlug(input.slug);
  const dir = path.join(PROGRAMS_DIR, slug);
  if (await fileExists(path.join(dir, "scope.md"))) {
    throw new Error("A program with this identifier already exists");
  }
  const now = new Date().toISOString();
  const program: Program = {
    slug,
    name: input.name,
    platform: input.platform || "private",
    description: input.description || "",
    authorized: input.authorized,
    authorizationReference: input.authorizationReference,
    inScope: dedupe(input.inScope),
    outOfScope: dedupe(input.outOfScope ?? []),
    forbiddenActions: [],
    rules: dedupe(input.rules ?? []),
    rps: input.rps,
    concurrency: input.concurrency,
    maxRequestsPerMinute: input.maxRequestsPerMinute,
    status: "active",
    createdAt: now,
    updatedAt: now,
  };
  await fs.mkdir(dir, { recursive: true });
  await writeTextAtomic(path.join(dir, "scope.json"), JSON.stringify(scopeJson(program), null, 2));
  await writeTextAtomic(path.join(dir, "scope.md"), scopeMarkdown(program));
  await writeTextAtomic(path.join(dir, "program.md"), programMarkdown(program));
  await writeTextAtomic(path.join(dir, "out_of_scope.md"), outOfScopeMarkdown(program));
  await writeTextAtomic(path.join(dir, "rules.md"), rulesMarkdown(program));
  await writeTextAtomic(
    path.join(dir, "web.json"),
    JSON.stringify({ status: program.status, createdAt: now, updatedAt: now }, null, 2),
  );

  const resultRoot = path.join(RESULTS_DIR, slug);
  for (const sub of ["reconnaissance", "endpoints", "vulnerabilities", "evidence", "reports"]) {
    await fs.mkdir(path.join(resultRoot, sub), { recursive: true });
  }
  return program;
}

export async function updateProgram(slug: string, input: ProgramUpdateInput): Promise<Program> {
  const existing = await getProgram(slug);
  if (!existing) throw new Error("Program not found");
  const now = new Date().toISOString();
  const merged: Program = {
    ...existing,
    ...Object.fromEntries(Object.entries(input).filter(([, v]) => v !== undefined)),
    slug: existing.slug,
    name: input.name ?? existing.name,
    inScope: input.inScope ? dedupe(input.inScope) : existing.inScope,
    outOfScope: input.outOfScope ? dedupe(input.outOfScope) : existing.outOfScope,
    rules: input.rules ? dedupe(input.rules) : existing.rules,
    status: input.status ?? existing.status,
    createdAt: existing.createdAt,
    updatedAt: now,
  };
  const dir = path.join(PROGRAMS_DIR, existing.slug);
  await writeTextAtomic(path.join(dir, "scope.json"), JSON.stringify(scopeJson(merged), null, 2));
  await writeTextAtomic(path.join(dir, "scope.md"), scopeMarkdown(merged));
  await writeTextAtomic(path.join(dir, "program.md"), programMarkdown(merged));
  await writeTextAtomic(path.join(dir, "out_of_scope.md"), outOfScopeMarkdown(merged));
  await writeTextAtomic(path.join(dir, "rules.md"), rulesMarkdown(merged));
  await writeTextAtomic(
    path.join(dir, "web.json"),
    JSON.stringify({ status: merged.status, createdAt: merged.createdAt, updatedAt: now }, null, 2),
  );
  return merged;
}

export async function deleteProgram(slug: string): Promise<void> {
  const safe = safeSlug(slug);
  const dir = path.join(PROGRAMS_DIR, safe);
  if (!(await fileExists(path.join(dir, "scope.md"))) && !(await fileExists(path.join(dir, "scope.json")))) {
    throw new Error("Program not found");
  }
  await fs.rm(dir, { recursive: true, force: true });
}
