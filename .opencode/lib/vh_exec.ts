import { spawnSync } from "node:child_process"

export function runVh(argv: string[], cwd: string, timeoutMs = 120_000): string {
  const r = spawnSync("python3", ["scripts/vh", ...argv], {
    cwd,
    encoding: "utf8",
    timeout: timeoutMs,
    env: { ...process.env, PYTHONUNBUFFERED: "1" },
  })
  const out = [r.stdout, r.stderr].filter(Boolean).join("\n").trim()
  if (r.error) return `error: ${r.error.message}`
  if (r.status !== 0) return `exit ${r.status}\n${out}`.trim()
  return out || "(no output)"
}

export function withProgram(argv: string[], program?: string): string[] {
  return program ? [...argv, "--program", program] : argv
}
