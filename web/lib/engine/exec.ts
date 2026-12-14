import { execFile } from "node:child_process";
import { promisify } from "node:util";
import path from "node:path";
import { ROOT, safeSlug } from "./root";

const execFileAsync = promisify(execFile);

export interface ExecResult {
  command: string;
  exitCode: number;
  stdout: string;
  stderr: string;
  timedOut: boolean;
  aborted: boolean;
  durationMs: number;
}

export type EngineCommand =
  | { kind: "scopeShow"; target: string }
  | { kind: "scopeCheck"; target: string; url: string }
  | { kind: "plan"; target: string }
  | { kind: "status"; target: string }
  | { kind: "recon"; target: string; active?: boolean; noProbe?: boolean; domains?: string[] }
  | { kind: "fingerprint"; target: string; all?: boolean; url?: string }
  | { kind: "misconfig"; target: string; all?: boolean; url?: string; noTls?: boolean }
  | { kind: "graphql"; target: string; all?: boolean; url?: string }
  | { kind: "api"; target: string; all?: boolean; url?: string }
  | { kind: "validate"; target: string; all?: boolean; findingId?: string }
  | { kind: "report"; target: string; all?: boolean; findingId?: string; minSeverity?: string }
  | { kind: "dirs"; target: string; url: string; wordlist?: string };

const PYTHON = process.env.VULNHUNTER_PYTHON || "python3";
const DEFAULT_TIMEOUT_MS = 180_000;

export class EngineError extends Error {
  constructor(
    message: string,
    public readonly result?: ExecResult,
  ) {
    super(message);
    this.name = "EngineError";
  }
}

function assertHttpUrl(value: string): string {
  if (value.length > 2048) throw new EngineError("URL is too long");
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    throw new EngineError("Invalid URL");
  }
  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new EngineError("Only http/https URLs are allowed");
  }
  if (/[\u0000-\u001f\u007f]/.test(value)) {
    throw new EngineError("URL contains control characters");
  }
  return parsed.toString();
}

function safeDomain(value: string): string {
  const v = value.trim().toLowerCase();
  if (!/^[a-z0-9][a-z0-9.-]{0,252}$/.test(v) || v.includes("..")) {
    throw new EngineError("Invalid domain");
  }
  return v;
}

function safeWordlist(value: string): string {
  const v = value.trim();
  if (!/^[A-Za-z0-9][A-Za-z0-9._-]*\.txt$/.test(v)) {
    throw new EngineError("Invalid wordlist name");
  }
  return path.posix.join("wordlists", v);
}

export function buildArgs(cmd: EngineCommand): string[] {
  const target = safeSlug(cmd.target);
  const base = ["scripts/vh"];
  switch (cmd.kind) {
    case "scopeShow":
      return [...base, "scope", "show", "--target", target, "--json"];
    case "scopeCheck":
      return [...base, "scope", "check", assertHttpUrl(cmd.url), "--target", target, "--json"];
    case "plan":
      return [...base, "plan", "--target", target, "--json"];
    case "status":
      return [...base, "status", "--target", target, "--json"];
    case "recon": {
      const args = [...base, "recon", "--target", target, "--json"];
      if (cmd.active) args.push("--active");
      if (cmd.noProbe) args.push("--no-probe");
      for (const d of cmd.domains ?? []) args.push("--domain", safeDomain(d));
      return args;
    }
    case "fingerprint": {
      const args = [...base, "fingerprint", "--target", target, "--json"];
      if (cmd.all) args.push("--all");
      else if (cmd.url) args.push(assertHttpUrl(cmd.url));
      return args;
    }
    case "misconfig": {
      const args = [...base, "misconfig", "--target", target, "--json"];
      if (cmd.all) args.push("--all");
      else if (cmd.url) args.push(assertHttpUrl(cmd.url));
      if (cmd.noTls) args.push("--no-tls");
      return args;
    }
    case "graphql": {
      const args = [...base, "graphql", "--target", target, "--json"];
      if (cmd.all) args.push("--all");
      else if (cmd.url) args.push(assertHttpUrl(cmd.url));
      return args;
    }
    case "api": {
      const args = [...base, "api", "--target", target, "--json"];
      if (cmd.all) args.push("--all");
      else if (cmd.url) args.push(assertHttpUrl(cmd.url));
      return args;
    }
    case "validate": {
      const args = [...base, "validate", "--target", target, "--json"];
      if (cmd.all) args.push("--all");
      else if (cmd.findingId) args.push(cmd.findingId);
      return args;
    }
    case "report": {
      const args = [...base, "report", "--target", target];
      if (cmd.all) args.push("--all");
      else if (cmd.findingId) args.push("--finding", cmd.findingId);
      if (cmd.minSeverity) args.push("--min-severity", cmd.minSeverity);
      return args;
    }
    case "dirs": {
      const args = [...base, "dirs", "--target", target, "--json", "--url", assertHttpUrl(cmd.url)];
      if (cmd.wordlist) args.push("--wordlist", safeWordlist(cmd.wordlist));
      return args;
    }
  }
}

export async function runEngine(
  cmd: EngineCommand,
  timeoutMs = DEFAULT_TIMEOUT_MS,
  signal?: AbortSignal,
): Promise<ExecResult> {
  const args = buildArgs(cmd);
  const command = [PYTHON, ...args].join(" ");
  const started = Date.now();
  if (signal?.aborted) {
    return {
      command,
      exitCode: 1,
      stdout: "",
      stderr: "Cancelled by operator",
      timedOut: false,
      aborted: true,
      durationMs: 0,
    };
  }
  const env: NodeJS.ProcessEnv = {
    PATH: process.env.PATH ?? "/usr/local/bin:/usr/bin:/bin",
    HOME: process.env.HOME ?? ROOT,
    LANG: process.env.LANG ?? "C.UTF-8",
    PYTHONUNBUFFERED: "1",
    VULNHUNTER_ROOT: ROOT,
    NODE_ENV: process.env.NODE_ENV ?? "production",
  };
  try {
    const { stdout, stderr } = await execFileAsync(PYTHON, args, {
      cwd: ROOT,
      timeout: timeoutMs,
      maxBuffer: 20 * 1024 * 1024,
      env,
      windowsHide: true,
      signal,
    });
    return {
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
    const aborted = Boolean(signal?.aborted) || err.name === "AbortError";
    const timedOut = !aborted && (Boolean(err.killed) || err.signal === "SIGTERM");
    const exitCode = typeof err.code === "number" ? err.code : 1;
    const result: ExecResult = {
      command,
      exitCode,
      stdout: err.stdout ?? "",
      stderr: aborted ? "Cancelled by operator" : err.stderr ?? err.message ?? "",
      timedOut,
      aborted,
      durationMs: Date.now() - started,
    };
    if (exitCode === 2) {
      throw new EngineError("Engine is not available or the program directory is missing", result);
    }
    return result;
  }
}

export function parseJsonOutput<T>(result: ExecResult): T | null {
  const text = result.stdout.trim();
  if (!text) return null;
  const start = text.indexOf("{");
  const startArr = text.indexOf("[");
  const idx = start === -1 ? startArr : startArr === -1 ? start : Math.min(start, startArr);
  if (idx < 0) return null;
  try {
    return JSON.parse(text.slice(idx)) as T;
  } catch {
    return null;
  }
}

export { PYTHON };
