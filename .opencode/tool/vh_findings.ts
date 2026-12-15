import { tool } from "@opencode-ai/plugin"
import { runVh, withProgram } from "../lib/vh_exec"

export default tool({
  description:
    "List every recorded finding, or show one finding by id, with its status and evidence. Read-only.",
  args: {
    finding_id: tool.schema.string().optional().describe("Show only this finding id"),
    severity: tool.schema.string().optional().describe("Filter by severity"),
    status: tool.schema.string().optional().describe("Filter by status (candidate, needs_review, validated, rejected, duplicate, informational)"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const argv = ["findings"]
    if (args.finding_id) argv.push(args.finding_id)
    if (args.severity) argv.push("--severity", args.severity)
    if (args.status) argv.push("--status", args.status)
    return runVh([...withProgram(argv, args.program), "--json"], context.directory)
  },
})
