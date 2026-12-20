import { tool } from "@opencode-ai/plugin"
import { runVh, withProgram } from "../lib/vh_exec"

export default tool({
  description:
    "Analyze program rules into the deterministic policy (eligible/prohibited vulnerability classes, approval gates, required headers, rate limits) or render the compliance report. Never probes the target.",
  args: {
    action: tool.schema
      .enum(["analyze", "report"])
      .optional()
      .describe("analyze (default) writes program-policy.json and checks readiness; report renders the compliance report"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const action = args.action ?? "analyze"
    const argv = ["policy", action]
    return runVh([...withProgram(argv, args.program), "--json"], context.directory)
  },
})
