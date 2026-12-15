import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { promises as fs } from "node:fs";
import os from "node:os";
import path from "node:path";
import { AGENTS_DIR, ROOT, safeSlug } from "./root";
import type { ExecResult } from "./exec";

const execFileAsync = promisify(execFile);

export const CLAUDE_SH = path.join(ROOT, "claude.sh");
export const DEFAULT_LLM_TIMEOUT_MS = Number(process.env.VULNHUNTER_LLM_TIMEOUT_MS || 900_000);
export const CLAUDE_ALLOWED_TOOLS =
  "Read,Glob,Grep,Write(results/**),Edit(results/**),TodoWrite,Bash(python3 scripts/vh:*)";

// Filesystem paths an agent must never modify. The authorization guard lives in
// scripts/ and programs/, and the runtime config/launcher in config/ + claude.sh:
// if an agent could rewrite any of these it could silently turn the guard off, so
// they are denied explicitly on top of the results/**-only Write/Edit allow-list.
export const CLAUDE_DISALLOWED_TOOLS = [
  "Write(scripts/**)", "Write(programs/**)", "Write(config/**)", "Write(web/**)",
  "Write(agents/**)", "Write(.claude/**)", "Write(claude.sh)", "Write(Makefile)",
  "Write(package.json)",
  "Edit(scripts/**)", "Edit(programs/**)", "Edit(config/**)", "Edit(web/**)",
  "Edit(agents/**)", "Edit(.claude/**)", "Edit(claude.sh)", "Edit(Makefile)",
  "Edit(package.json)",
].join(",");

export class AgentRunnerError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "AgentRunnerError";
  }
}

export interface AgentRunResult extends ExecResult {
  agent: string;
}

export function validateAgentName(name: string): string {
  const cleaned = name.trim();
  if (!/^[a-z][a-z0-9_-]{0,60}$/.test(cleaned)) {
    throw new AgentRunnerError("Invalid agent name");
  }
  return safeSlug(cleaned);
}

export async function listKnownAgents(): Promise<string[]> {
  const entries = await fs.readdir(AGENTS_DIR).catch(() => []);
  return entries
    .filter((entry) => entry.endsWith(".md"))
    .map((entry) => entry.replace(/\.md$/, ""))
    .filter((name) => /^[a-z][a-z0-9_-]{0,60}$/.test(name))
    .sort();
}

export async function assertKnownAgent(name: string): Promise<string> {
  const agent = validateAgentName(name);
  const known = await listKnownAgents();
  if (!known.includes(agent)) {
    throw new AgentRunnerError(`Unknown agent: ${agent}`);
  }
  return agent;
}

export function buildClaudeArgs(agent: string, prompt: string): string[] {
  const safeAgent = validateAgentName(agent);
  if (!prompt.trim()) throw new AgentRunnerError("Agent prompt cannot be empty");
  return [
    "--print",
    "--no-session-persistence",
    "--agent",
    safeAgent,
    "--permission-mode",
    "dontAsk",
    "--permission-prompts",
    "none",
    "--allowedTools",
    CLAUDE_ALLOWED_TOOLS,
    "--disallowedTools",
    CLAUDE_DISALLOWED_TOOLS,
    "--setting-sources",
    "project",
    prompt,
  ];
}

function childEnv(): NodeJS.ProcessEnv {
  const home = process.env.HOME || os.homedir();
  const pathParts = [
    process.env.PATH,
    path.join(home, ".local", "bin"),
    "/usr/local/bin",
    "/usr/bin",
    "/bin",
  ].filter(Boolean) as string[];
  const env: NodeJS.ProcessEnv = {
    PATH: Array.from(new Set(pathParts.join(path.delimiter).split(path.delimiter))).join(path.delimiter),
    HOME: home,
    LANG: process.env.LANG ?? "C.UTF-8",
    TERM: process.env.TERM ?? "dumb",
    NODE_ENV: process.env.NODE_ENV ?? "production",
    PYTHONUNBUFFERED: "1",
    VULNHUNTER_ROOT: ROOT,
  };
  for (const key of ["USER", "SHELL", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "XDG_CONFIG_HOME"]) {
    if (process.env[key]) env[key] = process.env[key];
  }
  return env;
}

export async function runClaudeAgent(options: {
  agent: string;
  prompt: string;
  timeoutMs?: number;
  signal?: AbortSignal;
}): Promise<AgentRunResult> {
  const agent = await assertKnownAgent(options.agent);
  const args = buildClaudeArgs(agent, options.prompt);
  const command = `./claude.sh --print --agent ${agent}`;
  const started = Date.now();
  const timeoutMs = options.timeoutMs ?? DEFAULT_LLM_TIMEOUT_MS;

  if (options.signal?.aborted) {
    return {
      agent,
      command,
      exitCode: 1,
      stdout: "",
      stderr: "Cancelled by operator",
      timedOut: false,
      aborted: true,
      durationMs: 0,
    };
  }

  try {
    await fs.access(CLAUDE_SH);
  } catch {
    throw new AgentRunnerError("claude.sh is missing from the project root");
  }

  try {
    const { stdout, stderr } = await execFileAsync(CLAUDE_SH, args, {
      cwd: ROOT,
      timeout: timeoutMs,
      maxBuffer: 20 * 1024 * 1024,
      env: childEnv(),
      windowsHide: true,
      signal: options.signal,
    });
    return {
      agent,
      command,
      exitCode: 0,
      stdout,
      stderr,
      timedOut: false,
      aborted: false,
      durationMs: Date.now() - started,
    };
  } catch (error) {
    const err = error as {
      name?: string;
      code?: number | string;
      killed?: boolean;
      signal?: string;
      stdout?: string;
      stderr?: string;
      message?: string;
    };
    const aborted = Boolean(options.signal?.aborted) || err.name === "AbortError";
    const timedOut = !aborted && (Boolean(err.killed) || err.signal === "SIGTERM");
    const exitCode = typeof err.code === "number" ? err.code : 1;
    return {
      agent,
      command,
      exitCode,
      stdout: err.stdout ?? "",
      stderr: aborted ? "Cancelled by operator" : err.stderr ?? err.message ?? "",
      timedOut,
      aborted,
      durationMs: Date.now() - started,
    };
  }
}
