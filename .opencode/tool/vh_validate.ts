import { tool } from "@opencode-ai/plugin"
import { runVh, withProgram } from "../lib/vh_exec"

export default tool({
  description:
    "Run the deterministic 7-question validation gate on one finding (or all with all=true). Read-only with respect to the target: it reads captured evidence only, never re-tests.",
  args: {
    finding_id: tool.schema.string().optional().describe("Finding id to validate"),
    all: tool.schema.boolean().optional().describe("Validate every candidate finding"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const argv = ["validate"]
    if (args.all) argv.push("--all")
    else if (args.finding_id) argv.push(args.finding_id)
    return runVh([...withProgram(argv, args.program), "--json"], context.directory)
  },
})
