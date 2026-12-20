import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { promises as fs } from "node:fs";
import os from "node:os";
import path from "node:path";
import { AGENTS_DIR, ROOT, safeSlug } from "./root";
import type { ExecResult } from "./exec";

const execFileAsync = promisify(execFile);

export const CLAUDE_LOCAL = path.join(ROOT, "models", "claude_local");
export const OPENCODE_BIN = "opencode";
export const DEFAULT_LLM_TIMEOUT_MS = Number(process.env.VULNHUNTER_LLM_TIMEOUT_MS || 900_000);
export const CLAUDE_ALLOWED_TOOLS =
  "Read,Glob,Grep,Write(results/**),Edit(results/**),TodoWrite,Bash(python3 scripts/vh:*)";
/** Load every harness file in the repository: project (.claude/settings.json, CLAUDE.md, agents, skills) plus local overrides. */
export const CLAUDE_SETTING_SOURCES = "project,local";

// ---------------------------------------------------------------------------
// Runtime selection: the operator picks OpenCode or Claude Code per run (and
// a default in Settings). Claude is no longer the hard-coded default: the
// fallback chain is per-run choice -> VULNHUNTER_AGENT_RUNTIME env -> the
// configured default in config/local.json (llm.runtime) -> "opencode".
// ---------------------------------------------------------------------------

export type AgentRuntime = "opencode" | "claude";

export const AGENT_RUNTIMES: readonly AgentRuntime[] = ["opencode", "claude"];
export const DEFAULT_AGENT_RUNTIME: AgentRuntime = "opencode";

export const RUNTIME_LABEL: Record<AgentRuntime, string> = {
  opencode: "OpenCode",
  claude: "Claude Code (models/claude_local)",
};

export function isAgentRuntime(value: unknown): value is AgentRuntime {
  return value === "opencode" || value === "claude";
}

/** Accept "opencode" / "claude" / the legacy "claude.sh" or "claude_local" labels. */
export function normalizeRuntime(value: unknown): AgentRuntime | undefined {
  if (typeof value !== "string") return undefined;
  const cleaned = value.trim().toLowerCase();
  if (cleaned === "opencode") return "opencode";
  if (
    cleaned === "claude" ||
    cleaned === "claude.sh" ||
    cleaned === "./claude.sh" ||
    cleaned === "claude_local" ||
    cleaned === "./models/claude_local" ||
    cleaned === "models/claude_local"
  ) {
    return "claude";
  }
  return undefined;
}

export function resolveRuntime(preferred?: unknown, configured?: unknown): AgentRuntime {
  return (
    normalizeRuntime(preferred) ??
    normalizeRuntime(process.env.VULNHUNTER_AGENT_RUNTIME) ??
    normalizeRuntime(configured) ??
    DEFAULT_AGENT_RUNTIME
  );
}

const MODEL_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._\-/:[\]@+]{0,199}$/;

/**
 * Validate a model id for either runtime. OpenCode ids are `provider/model`
 * (e.g. `opencode/muse-ember-1.1-free`); Claude ids are bare Anthropic-style
 * names (e.g. `deepseek-v4-pro[1m]`). Both are space/control-free tokens.
 */
export function validateModelId(model: string | undefined | null): string | undefined {
  if (model === undefined || model === null) return undefined;
  const cleaned = model.trim();
  if (!cleaned) return undefined;
  if (!MODEL_PATTERN.test(cleaned) || /[\u0000-\u001f\u007f]/.test(cleaned)) {
    throw new AgentRunnerError(`Invalid model id: ${cleaned.slice(0, 80)}`);
  }
  return cleaned;
}

// Filesystem paths an agent must never modify. The authorization guard lives in
// scripts/ and programs/, and the runtime config/launcher in config/ + models/claude_local:
// if an agent could rewrite any of these it could silently turn the guard off, so
// they are denied explicitly on top of the results/**-only Write/Edit allow-list.
// They also deny the launcher itself (claude.sh legacy + models/claude_local).
export const CLAUDE_DISALLOWED_TOOLS = [
  "Write(scripts/**)", "Write(programs/**)", "Write(config/**)", "Write(web/**)",
  "Write(agents/**)", "Write(.claude/**)", "Write(claude.sh)", "Write(models/**)", "Write(Makefile)",
  "Write(package.json)",
  "Edit(scripts/**)", "Edit(programs/**)", "Edit(config/**)", "Edit(web/**)",
  "Edit(agents/**)", "Edit(.claude/**)", "Edit(claude.sh)", "Edit(models/**)", "Edit(Makefile)",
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
  runtime: AgentRuntime;
  model?: string;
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
    CLAUDE_SETTING_SOURCES,
    prompt,
  ];
}

/**
 * `opencode run` args. The agent comes from .opencode/agents/ (synced from
 * agents/, with each spec's tool allow-list in its frontmatter); `--auto`
 * auto-approves permissions that are not explicitly denied, mirroring
 * Claude's `dontAsk` mode for unattended runs. The model is passed as
 * `--model provider/model` when one is selected.
 */
export function buildOpencodeArgs(agent: string, prompt: string, model?: string): string[] {
  const safeAgent = validateAgentName(agent);
  if (!prompt.trim()) throw new AgentRunnerError("Agent prompt cannot be empty");
  const validatedModel = validateModelId(model);
  return [
    "run",
    "--agent",
    safeAgent,
    ...(validatedModel ? ["--model", validatedModel] : []),
    "--auto",
    prompt,
  ];
}

export function buildAgentArgs(
  runtime: AgentRuntime,
  agent: string,
  prompt: string,
  model?: string,
): string[] {
  return runtime === "claude"
    ? buildClaudeArgs(agent, prompt)
    : buildOpencodeArgs(agent, prompt, model);
}

/** Human-readable command for logs/UI. Claude's model rides in the environment (models/claude_local), so it is shown parenthetically. */
export function describeRuntimeCommand(runtime: AgentRuntime, agent: string, model?: string): string {
  const safeAgent = validateAgentName(agent);
  const validatedModel = validateModelId(model);
  if (runtime === "claude") {
    return `./models/claude_local --print --agent ${safeAgent}${validatedModel ? ` (model: ${validatedModel})` : ""}`;
  }
  return `opencode run --agent ${safeAgent}${validatedModel ? ` --model ${validatedModel}` : ""}`;
}

function childEnv(extra?: Record<string, string>): NodeJS.ProcessEnv {
  const home = process.env.HOME || os.homedir();
  const pathParts = [
    process.env.PATH,
    path.join(home, ".local", "bin"),
    path.join(home, ".opencode", "bin"),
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
    ...extra,
  };
  for (const key of ["USER", "SHELL", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "SSL_CERT_FILE", "XDG_CONFIG_HOME"]) {
    if (process.env[key]) env[key] = process.env[key];
  }
  return env;
}

export interface AgentRunOptions {
  agent: string;
  prompt: string;
  runtime?: AgentRuntime | string;
  /** Model override for this run; falls back to the configured default for the runtime. */
  model?: string;
  timeoutMs?: number;
  signal?: AbortSignal;
}

interface ExecLikeError {
  name?: string;
  code?: number | string;
  killed?: boolean;
  signal?: string;
  stdout?: string;
  stderr?: string;
  message?: string;
}

async function execAgentRun(
  options: AgentRunOptions & { runtime: AgentRuntime; model?: string },
  binary: string,
  args: string[],
  command: string,
  envExtra?: Record<string, string>,
): Promise<AgentRunResult> {
  const { agent, runtime, model } = options;
  const started = Date.now();
  const timeoutMs = options.timeoutMs ?? DEFAULT_LLM_TIMEOUT_MS;

  if (options.signal?.aborted) {
    return {
      agent, runtime, ...(model ? { model } : {}),
      command, exitCode: 1, stdout: "", stderr: "Cancelled by operator",
      timedOut: false, aborted: true, durationMs: 0,
    };
  }

  try {
    const { stdout, stderr } = await execFileAsync(binary, args, {
      cwd: ROOT,
      timeout: timeoutMs,
      maxBuffer: 20 * 1024 * 1024,
      env: childEnv(envExtra),
      windowsHide: true,
      signal: options.signal,
    });
    return {
      agent, runtime, ...(model ? { model } : {}),
      command, exitCode: 0, stdout, stderr,
      timedOut: false, aborted: false, durationMs: Date.now() - started,
    };
  } catch (error) {
    const err = error as ExecLikeError;
    if (err.code === "ENOENT") {
      throw new AgentRunnerError(
        runtime === "opencode"
          ? "opencode binary not found on PATH — install OpenCode or choose the Claude runtime"
          : "claude binary not found on PATH (via models/claude_local) — install Claude Code or choose the OpenCode runtime",
      );
    }
    const aborted = Boolean(options.signal?.aborted) || err.name === "AbortError";
    const timedOut = !aborted && (Boolean(err.killed) || err.signal === "SIGTERM");
    const exitCode = typeof err.code === "number" ? err.code : 1;
    return {
      agent, runtime, ...(model ? { model } : {}),
      command, exitCode,
      stdout: err.stdout ?? "",
      stderr: aborted ? "Cancelled by operator" : err.stderr ?? err.message ?? "",
      timedOut, aborted, durationMs: Date.now() - started,
    };
  }
}

async function prepareRun(options: AgentRunOptions): Promise<{ agent: string; runtime: AgentRuntime; model?: string; prompt: string }> {
  const agent = await assertKnownAgent(options.agent);
  if (!options.prompt?.trim()) throw new AgentRunnerError("Agent prompt cannot be empty");
  return {
    agent,
    runtime: resolveRuntime(options.runtime),
    model: validateModelId(options.model),
    prompt: options.prompt,
  };
}

/**
 * Environment overrides handed to models/claude_local. The launcher owns its
 * endpoint/token/model defaults from the current folder harness; a per-run
 * model override and any ANTHROPIC_* variables explicitly set in the web
 * process are forwarded and win over those defaults.
 */
export function buildClaudeEnv(
  runModel: string | undefined,
  env: Record<string, string | undefined> = process.env,
): Record<string, string> {
  const out: Record<string, string> = {};
  const model = validateModelId(runModel) || env.ANTHROPIC_MODEL;
  if (model) out.ANTHROPIC_MODEL = model;
  if (env.ANTHROPIC_BASE_URL) out.ANTHROPIC_BASE_URL = env.ANTHROPIC_BASE_URL;
  if (env.ANTHROPIC_AUTH_TOKEN) out.ANTHROPIC_AUTH_TOKEN = env.ANTHROPIC_AUTH_TOKEN;
  return out;
}

export async function runClaudeAgent(options: AgentRunOptions): Promise<AgentRunResult> {
  const prepared = await prepareRun({ ...options, runtime: "claude" });
  const args = buildClaudeArgs(prepared.agent, prepared.prompt);
  const command = describeRuntimeCommand("claude", prepared.agent, prepared.model);
  try {
    await fs.access(CLAUDE_LOCAL);
  } catch {
    throw new AgentRunnerError("models/claude_local is missing from the project");
  }
  // models/claude_local owns the endpoint/token/model defaults from the current
  // folder harness; per-run and explicit env overrides ride through the environment.
  const envExtra = buildClaudeEnv(prepared.model);
  return execAgentRun({ ...options, ...prepared }, CLAUDE_LOCAL, args, command, envExtra);
}

export async function runOpencodeAgent(options: AgentRunOptions): Promise<AgentRunResult> {
  const prepared = await prepareRun({ ...options, runtime: "opencode" });
  const args = buildOpencodeArgs(prepared.agent, prepared.prompt, prepared.model);
  const command = describeRuntimeCommand("opencode", prepared.agent, prepared.model);
  return execAgentRun({ ...options, ...prepared }, OPENCODE_BIN, args, command);
}

/** Dispatch to the operator-selected runtime (OpenCode or Claude Code via models/claude_local). */
export async function runAgent(options: AgentRunOptions): Promise<AgentRunResult> {
  const prepared = await prepareRun(options);
  return prepared.runtime === "claude"
    ? runClaudeAgent({ ...options, ...prepared })
    : runOpencodeAgent({ ...options, ...prepared });
}

export interface CatalogModel {
  id: string;
  name?: string;
  /** True when this exact provider/model is in `opencode models` output (runnable now). */
  available: boolean;
}

export interface ModelCatalogGroups {
  /** All zero-cost OpenCode-provider models from the models.dev catalog. */
  free: CatalogModel[];
  /** Every Gemini model under google / google-vertex / opencode. */
  gemini: CatalogModel[];
  /** Every Codex model under opencode / openai / github-copilot / azure*. */
  codex: CatalogModel[];
}

export interface RuntimeModels {
  runtime: AgentRuntime;
  models: string[];
  /** Effective configured model for this runtime, if any. */
  current?: string;
  installed: boolean;
  /** models.dev catalog groups (OpenCode runtime only; may need provider login). */
  catalog?: ModelCatalogGroups;
}

export const GEMINI_PROVIDERS = ["google", "google-vertex", "opencode"] as const;
export const CODEX_PROVIDERS = ["opencode", "openai", "github-copilot", "azure", "azure-cognitive-services"] as const;

interface CatalogEntry {
  name?: string;
  cost?: { input?: number; output?: number };
}

type ModelCatalog = Record<string, { name?: string; models?: Record<string, CatalogEntry> }>;

/**
 * Group a parsed models.dev catalog into the dashboard's model families:
 * OpenCode free (zero-cost opencode-provider models), all Gemini, all Codex.
 * Pure + exported for tests; reseller duplicates (kilo, vercel, ...) are
 * intentionally excluded — only canonical providers are listed.
 */
export function categorizeCatalogModels(
  catalog: ModelCatalog,
  available: string[],
): ModelCatalogGroups {
  const availableSet = new Set(available);
  const toModel = (provider: string, modelId: string, entry: CatalogEntry): CatalogModel => {
    const id = `${provider}/${modelId}`;
    return { id, ...(entry.name ? { name: entry.name } : {}), available: availableSet.has(id) };
  };
  const collect = (providers: readonly string[], match: (modelId: string, entry: CatalogEntry) => boolean): CatalogModel[] => {
    const out: CatalogModel[] = [];
    for (const provider of providers) {
      const models = catalog[provider]?.models ?? {};
      for (const [modelId, entry] of Object.entries(models)) {
        if (match(modelId, entry ?? {})) out.push(toModel(provider, modelId, entry ?? {}));
      }
    }
    return out.sort((a, b) => a.id.localeCompare(b.id));
  };
  return {
    free: collect(["opencode"], (_id, entry) => entry.cost?.input === 0 && entry.cost?.output === 0),
    gemini: collect(GEMINI_PROVIDERS, (modelId) => modelId.toLowerCase().includes("gemini")),
    codex: collect(CODEX_PROVIDERS, (modelId) => modelId.toLowerCase().includes("codex")),
  };
}

function catalogPath(): string {
  const cacheHome = process.env.XDG_CACHE_HOME || path.join(process.env.HOME || os.homedir(), ".cache");
  return path.join(cacheHome, "opencode", "models.json");
}

let catalogCache: { at: number; mtimeMs: number; parsed: ModelCatalog } | null = null;

/** Read + group the local models.dev cache OpenCode itself maintains. Fail-soft: no file -> no groups. */
async function loadCatalogGroups(available: string[]): Promise<ModelCatalogGroups | undefined> {
  const file = catalogPath();
  try {
    const stat = await fs.stat(file);
    if (!catalogCache || catalogCache.mtimeMs !== stat.mtimeMs || Date.now() - catalogCache.at > 5 * 60_000) {
      const parsed = JSON.parse(await fs.readFile(file, "utf-8")) as ModelCatalog;
      catalogCache = { at: Date.now(), mtimeMs: stat.mtimeMs, parsed };
    }
    // Availability is recomputed against the current `opencode models` output.
    return categorizeCatalogModels(catalogCache.parsed, available);
  } catch {
    return undefined;
  }
}

let opencodeModelsCache: { at: number; models: string[] } | null = null;

/**
 * Model catalogue for the dashboard model picker. OpenCode lists every
 * authenticated `provider/model` via `opencode models`; Claude Code accepts
 * a free-form model id, so the catalogue is just the configured id (the
 * picker still allows typing any id).
 */
export async function listRuntimeModels(
  runtime: AgentRuntime,
  current?: string,
): Promise<RuntimeModels> {
  const currentModel = validateModelId(current);
  if (runtime === "claude") {
    let installed = false;
    try {
      await fs.access(CLAUDE_LOCAL);
      installed = true;
    } catch {
      installed = false;
    }
    return {
      runtime,
      models: currentModel ? [currentModel] : [],
      ...(currentModel ? { current: currentModel } : {}),
      installed,
    };
  }

  if (!opencodeModelsCache || Date.now() - opencodeModelsCache.at > 60_000) {
    try {
      const { stdout } = await execFileAsync(OPENCODE_BIN, ["models"], {
        cwd: ROOT,
        timeout: 20_000,
        maxBuffer: 4 * 1024 * 1024,
        env: childEnv(),
        windowsHide: true,
      });
      const models = stdout
        .split("\n")
        .map((line) => line.trim())
        .filter((line) => /^[A-Za-z0-9][A-Za-z0-9._\-/:[\]@+]{0,199}$/.test(line) && line.includes("/"))
        .slice(0, 500);
      opencodeModelsCache = { at: Date.now(), models };
    } catch {
      const catalog = await loadCatalogGroups([]);
      return {
        runtime,
        models: currentModel ? [currentModel] : [],
        ...(currentModel ? { current: currentModel } : {}),
        installed: false,
        ...(catalog ? { catalog } : {}),
      };
    }
  }
  const catalog = await loadCatalogGroups(opencodeModelsCache.models);
  return {
    runtime,
    models: opencodeModelsCache.models,
    ...(currentModel ? { current: currentModel } : {}),
    installed: true,
    ...(catalog ? { catalog } : {}),
  };
}
