import { runVh, withProgram } from "./vh_exec"

export function runArtex(
  name: string,
  args: unknown,
  cwd: string,
  program?: string,
  agent = "worker",
): string {
  const argv = ["artex", name, "--agent", agent, "--args", JSON.stringify(args ?? {})]
  return runVh([...withProgram(argv, program), "--json"], cwd)
}
