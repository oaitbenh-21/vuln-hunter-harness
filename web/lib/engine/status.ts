import { execFile } from "node:child_process";
import { promisify } from "node:util";
import path from "node:path";
import { ROOT } from "./root";
import { readJson } from "./json";

const execFileAsync = promisify(execFile);

export interface EngineStatus {
  ok: boolean;
  version: string;
  python: string;
  pythonVersion: string;
  node: string;
  opencode: string;
  opencodeVersion: string;
  claude: string;
  claudeVersion: string;
  root: string;
  configPresent: boolean;
  error: string;
}

async function run(bin: string, args: string[], timeout = 8000): Promise<string> {
  try {
    const { stdout } = await execFileAsync(bin, args, { cwd: ROOT, timeout });
    return stdout.trim();
  } catch {
    return "";
  }
}

export async function getEngineStatus(): Promise<EngineStatus> {
  const python = process.env.VULNHUNTER_PYTHON || "python3";
  const [versionOut, pythonVersion, node, opencodeVersion, claudeVersion] = await Promise.all([
    run(python, ["scripts/vh", "--version"]),
    run(python, ["--version"]),
    run(process.execPath, ["--version"]),
    run("opencode", ["--version"]),
    run("claude", ["--version"]),
  ]);
  const config = await readJson<Record<string, unknown> | null>(path.join(ROOT, "config", "vulnhunter.json"), null);
  return {
    ok: versionOut.startsWith("VulnHunter"),
    version: versionOut || "unknown",
    python,
    pythonVersion,
    node,
    opencode: "opencode",
    opencodeVersion: opencodeVersion || "not found",
    claude: "claude",
    claudeVersion: claudeVersion || "not found",
    root: ROOT,
    configPresent: config !== null,
    error: versionOut ? "" : "Engine did not respond. Check the Python environment and scripts/vh.",
  };
}
