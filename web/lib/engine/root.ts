import path from "node:path";
import { fileURLToPath } from "node:url";

export function projectRoot(): string {
  const configured = process.env.VULNHUNTER_ROOT;
  if (configured && configured.trim()) {
    return path.resolve(configured.trim());
  }
  // This module lives at <repo>/web/lib/engine/root.ts; the repo root is three
  // directories up (engine -> lib -> web -> repo). Resolving from the module
  // location keeps the control panel correct regardless of the process cwd.
  return path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "..");
}

export const ROOT = projectRoot();
export const PROGRAMS_DIR = path.join(ROOT, "programs");
export const RESULTS_DIR = path.join(ROOT, "results");
export const DATA_DIR = path.join(ROOT, "data");
export const LOGS_DIR = path.join(ROOT, "logs");
export const CONFIG_DIR = path.join(ROOT, "config");
export const WORDLISTS_DIR = path.join(ROOT, "wordlists");
export const AGENTS_DIR = path.join(ROOT, "agents");
export const COMMANDS_DIR = path.join(ROOT, ".opencode", "commands");
export const WEB_DATA_DIR = path.join(DATA_DIR, "web");
export const WEB_ACTIVITY = path.join(WEB_DATA_DIR, "activity.jsonl");
export const WEB_ASSESSMENTS = path.join(WEB_DATA_DIR, "assessments.json");
export const WEB_AUTH = path.join(CONFIG_DIR, "web-auth.json");

export class PathSecurityError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "PathSecurityError";
  }
}

/** Resolve a path under the project root, rejecting traversal and absolute escapes. */
export function safeResolve(...parts: string[]): string {
  const resolved = path.resolve(ROOT, ...parts);
  const rel = path.relative(ROOT, resolved);
  if (rel.startsWith("..") || path.isAbsolute(rel)) {
    throw new PathSecurityError("Path escapes the project root");
  }
  return resolved;
}

/** Reject slugs/names that could traverse or hide path separators. */
export function safeSlug(value: string): string {
  const cleaned = value.trim().toLowerCase();
  if (!/^[a-z0-9][a-z0-9._-]{0,80}$/.test(cleaned)) {
    throw new PathSecurityError("Invalid identifier");
  }
  return cleaned;
}
