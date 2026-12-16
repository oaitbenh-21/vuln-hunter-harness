import path from "node:path";
import { ROOT } from "./root";
import { readJson, writeJsonAtomic } from "./json";
import { recordActivity } from "./activity";
import type { SettingsUpdateInput } from "@/lib/schemas";
import {
  normalizeRuntime,
  resolveRuntime,
  validateModelId,
  type AgentRuntime,
} from "./agent-runner";

export interface EngineConfig {
  engine?: { target?: string; programs_dir?: string; results_dir?: string; data_dir?: string; logs_dir?: string; wordlists_dir?: string };
  http?: Record<string, unknown>;
  safety?: Record<string, unknown>;
  recon?: Record<string, unknown>;
  dirfinder?: Record<string, unknown>;
  api?: Record<string, unknown>;
  graphql?: Record<string, unknown>;
  llm?: LlmConfig;
  [key: string]: unknown;
}

export interface LlmConfig {
  base_url?: string;
  api_key?: string;
  /** Claude Code model id (passed to models/claude_local). */
  model?: string;
  /** Default runtime when a run does not pick one: "opencode" | "claude". */
  runtime?: AgentRuntime;
  /** OpenCode model id in provider/model form (e.g. opencode/muse-ember-1.1-free). */
  opencode_model?: string;
}

export interface RuntimeDefaults {
  runtime: AgentRuntime;
  claudeModel?: string;
  opencodeModel?: string;
}

/** Effective runtime + per-runtime default models from config/local.json. */
export async function getRuntimeDefaults(): Promise<RuntimeDefaults> {
  const llm = await readLlm();
  const runtime = resolveRuntime(undefined, llm.runtime);
  return {
    runtime,
    claudeModel: validateModelId(llm.model),
    opencodeModel: validateModelId(llm.opencode_model),
  };
}

/** Default model for a runtime (per-run overrides win over this). */
export function defaultModelForRuntime(runtime: AgentRuntime, defaults: RuntimeDefaults): string | undefined {
  return runtime === "claude" ? defaults.claudeModel : defaults.opencodeModel;
}

const CONFIG_PATH = path.join(ROOT, "config", "vulnhunter.json");
const LOCAL_PATH = path.join(ROOT, "config", "local.json");

async function readLlm(): Promise<LlmConfig> {
  const local = await readJson<{ llm?: LlmConfig }>(LOCAL_PATH, {});
  return local.llm ?? {};
}

async function writeLlm(llm: LlmConfig): Promise<void> {
  const local = await readJson<Record<string, unknown>>(LOCAL_PATH, {});
  local.llm = llm;
  await writeJsonAtomic(LOCAL_PATH, local);
}

export async function getSettings(): Promise<{
  config: EngineConfig;
  environment: Record<string, string>;
  configPath: string;
  llmPath: string;
}> {
  const [config, llm] = await Promise.all([readJson<EngineConfig>(CONFIG_PATH, {}), readLlm()]);
  return {
    config: { ...config, llm },
    configPath: "config/vulnhunter.json",
    llmPath: "config/local.json",
    environment: {
      VULNHUNTER_ROOT: process.env.VULNHUNTER_ROOT ?? "(cwd)",
      VULNHUNTER_PYTHON: process.env.VULNHUNTER_PYTHON ?? "python3",
      NODE_ENV: process.env.NODE_ENV ?? "development",
      HTTPS_PROXY: process.env.HTTPS_PROXY ? "configured" : "",
    },
  };
}

export async function updateSettings(input: SettingsUpdateInput, actor: string): Promise<EngineConfig> {
  const current = await readJson<EngineConfig>(CONFIG_PATH, {});
  const next: EngineConfig = {
    ...current,
    http: { ...(current.http ?? {}), ...(input.http ?? {}) },
    safety: { ...(current.safety ?? {}), ...(input.safety ?? {}) },
  };
  await writeJsonAtomic(CONFIG_PATH, next);

  if (input.llm) {
    const llm = await readLlm();
    const merged: LlmConfig = { ...llm };
    if (input.llm.base_url !== undefined) merged.base_url = input.llm.base_url;
    if (input.llm.model !== undefined) merged.model = validateModelId(input.llm.model);
    if (input.llm.runtime !== undefined) merged.runtime = normalizeRuntime(input.llm.runtime);
    if (input.llm.opencode_model !== undefined) merged.opencode_model = validateModelId(input.llm.opencode_model);
    // Only overwrite the key when a non-empty value is provided (blank = keep existing).
    if (input.llm.api_key) merged.api_key = input.llm.api_key;
    await writeLlm(merged);
  }

  await recordActivity({
    actor,
    action: "settings.update",
    target: "",
    result: "ok",
    metadata: {
      http: input.http,
      safety: input.safety,
      llm: {
        base_url: input.llm?.base_url,
        model: input.llm?.model,
        runtime: input.llm?.runtime,
        opencode_model: input.llm?.opencode_model,
        api_key_set: Boolean(input.llm?.api_key),
      },
    },
  });
  return { ...next, llm: await readLlm() };
}
