import { execFile } from "node:child_process";
import { promisify } from "node:util";
import type { ToolInfo } from "@/types";

const execFileAsync = promisify(execFile);

const CATALOG: Array<{ name: string; category: string; description: string }> = [
  { name: "python3", category: "runtime", description: "Python runtime for the VulnHunter engine." },
  { name: "opencode", category: "runtime", description: "OpenCode CLI that runs the agent catalog." },
  { name: "claude", category: "runtime", description: "Claude Code CLI launched by models/claude_local for LLM agent runs." },
  { name: "node", category: "runtime", description: "Node.js runtime for the web control panel." },
  { name: "curl", category: "http", description: "Fallback HTTPS transfer for manual verification." },
  { name: "jq", category: "utility", description: "JSON processor used by several shell recipes." },
  { name: "subfinder", category: "recon", description: "Passive subdomain enumeration." },
  { name: "assetfinder", category: "recon", description: "Passive asset and subdomain discovery." },
  { name: "amass", category: "recon", description: "Attack-surface mapping and enum." },
  { name: "dnsx", category: "recon", description: "Fast DNS resolution and probing." },
  { name: "httpx", category: "recon", description: "HTTP probing and fingerprinting." },
  { name: "katana", category: "crawl", description: "Crawler for endpoint and URL discovery." },
  { name: "waybackurls", category: "crawl", description: "Historical URL collection." },
  { name: "gau", category: "crawl", description: "URL discovery from multiple archives." },
  { name: "ffuf", category: "fuzz", description: "Content and parameter fuzzing." },
  { name: "nuclei", category: "scan", description: "Template-driven vulnerability scanning." },
  { name: "nmap", category: "scan", description: "Service and port discovery (authorized use only)." },
];

let cache: { at: number; tools: ToolInfo[] } | null = null;
const TTL = 30_000;

async function resolveBinary(name: string): Promise<string> {
  try {
    const { stdout } = await execFileAsync("which", [name], { timeout: 4000 });
    return stdout.trim();
  } catch {
    return "";
  }
}

async function versionOf(name: string, binary: string): Promise<string> {
  if (!binary) return "";
  for (const args of [["--version"], ["-version"], ["-V"], ["version"]]) {
    try {
      const { stdout, stderr } = await execFileAsync(name, args, { timeout: 5000 });
      const line = `${stdout}\n${stderr}`.trim().split("\n")[0] ?? "";
      if (line) return line.slice(0, 120);
    } catch {
      // try next flag
    }
  }
  return "";
}

export async function listTools(force = false): Promise<ToolInfo[]> {
  if (!force && cache && Date.now() - cache.at < TTL) return cache.tools;
  const tools = await Promise.all(
    CATALOG.map(async (entry) => {
      const binary = await resolveBinary(entry.name);
      return {
        name: entry.name,
        category: entry.category,
        description: entry.description,
        installed: Boolean(binary),
        version: binary ? await versionOf(entry.name, binary) : "",
        path: binary,
      } satisfies ToolInfo;
    }),
  );
  cache = { at: Date.now(), tools };
  return tools;
}
