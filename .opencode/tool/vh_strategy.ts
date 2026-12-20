import { tool } from "@opencode-ai/plugin"
import { runVh, withProgram } from "../lib/vh_exec"

export default tool({
  description:
    "Generate a prioritized, hypothesis-driven test plan from the policy, scope, assets and findings (writes results/<target>/strategy.json and strategy.md). Tests whose class needs approval are marked requires_approval — never run those without explicit operator approval.",
  args: {
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const argv = ["strategy", "generate"]
    return runVh([...withProgram(argv, args.program), "--json"], context.directory)
  },
})
