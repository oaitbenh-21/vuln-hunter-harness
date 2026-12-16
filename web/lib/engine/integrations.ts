import { existsSync } from "node:fs";
import path from "node:path";
import { ROOT } from "./root";
import { readJson } from "./json";
import { listTools } from "./tools";
import type { Integration } from "@/types";

interface OpencodeConfig {
  mcp?: { servers?: Record<string, { enabled?: boolean; type?: string; command?: unknown; url?: string }> };
}

export async function listIntegrations(): Promise<Integration[]> {
  const config = await readJson<OpencodeConfig>(path.join(ROOT, "opencode.json"), {});
  const servers = config.mcp?.servers ?? {};
  const tools = await listTools();
  const installed = (name: string) => tools.find((t) => t.name === name)?.installed ?? false;

  const known: Array<{ key: string; label: string; type: string }> = [
    { key: "burpsuite", label: "Burp Suite MCP", type: "mcp" },
    { key: "browser", label: "Browser automation MCP", type: "mcp" },
  ];

  const out: Integration[] = known.map(({ key, label, type }) => {
    const server = servers[key];
    const configured = Boolean(server);
    const enabled = server?.enabled !== false;
    return {
      name: label,
      type,
      configured,
      enabled,
      status: configured ? (enabled ? "connected" : "unknown") : "not_configured",
      detail: configured
        ? `Configured in opencode.json (${server?.type ?? "local"}).`
        : `Add "${key}" to mcp.servers in opencode.json to enable.`,
    };
  });

  out.push({
    name: "OpenCode agent runtime",
    type: "runtime",
    configured: installed("opencode"),
    enabled: installed("opencode"),
    status: installed("opencode") ? "connected" : "error",
    detail: installed("opencode")
      ? `Agents and commands are discovered from .opencode/.`
      : "opencode binary not found on PATH.",
  });

  const claudeBin = installed("claude");
  const claudeLocal = existsSync(path.join(ROOT, "models", "claude_local"));
  out.push({
    name: "Claude Code LLM runtime",
    type: "llm",
    configured: claudeBin && claudeLocal,
    enabled: claudeBin && claudeLocal,
    status: claudeBin && claudeLocal ? "connected" : "error",
    detail: claudeBin && claudeLocal
      ? "Available when the Claude runtime is selected: ./models/claude_local (headless Claude Code) runs the agents in agents/ (synced to .claude/agents/) with the full project + local harness."
      : !claudeLocal
        ? "models/claude_local not found in the project."
        : "claude binary not found on PATH.",
  });

  const reconProviders = ["subfinder", "assetfinder", "amass"].filter(installed);
  out.push({
    name: "Passive recon providers",
    type: "tools",
    configured: reconProviders.length > 0,
    enabled: reconProviders.length > 0,
    status: reconProviders.length > 0 ? "connected" : "not_configured",
    detail: reconProviders.length
      ? `Available: ${reconProviders.join(", ")}.`
      : "No passive subdomain provider found (subfinder, assetfinder, amass).",
  });

  const proxy = process.env.HTTPS_PROXY ?? process.env.HTTP_PROXY ?? "";
  out.push({
    name: "Upstream proxy",
    type: "network",
    configured: Boolean(proxy),
    enabled: Boolean(proxy),
    status: proxy ? "connected" : "not_configured",
    detail: proxy ? `Routing through ${proxy}.` : "No HTTP(S)_PROXY set for the engine environment.",
  });

  return out;
}
