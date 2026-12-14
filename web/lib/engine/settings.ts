import path from "node:path";
import { ROOT } from "./root";
import { readJson, writeJsonAtomic } from "./json";
import { recordActivity } from "./activity";
import type { SettingsUpdateInput } from "@/lib/schemas";

export interface EngineConfig {
  engine?: { target?: string; programs_dir?: string; results_dir?: string; data_dir?: string; logs_dir?: string; wordlists_dir?: string };
  http?: Record<string, unknown>;
  safety?: Record<string, unknown>;
  recon?: Record<string, unknown>;
  dirfinder?: Record<string, unknown>;
  api?: Record<string, unknown>;
  graphql?: Record<string, unknown>;
  [key: string]: unknown;
}

const CONFIG_PATH = path.join(ROOT, "config", "vulnhunter.json");

export async function getSettings(): Promise<{
  config: EngineConfig;
  environment: Record<string, string>;
  configPath: string;
}> {
  const config = await readJson<EngineConfig>(CONFIG_PATH, {});
  return {
    config,
    configPath: "config/vulnhunter.json",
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
  await recordActivity({
    actor,
    action: "settings.update",
    target: "",
    result: "ok",
    metadata: { http: input.http, safety: input.safety },
  });
  return next;
}
