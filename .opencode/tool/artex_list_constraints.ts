import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "List registered allow/deny constraints. Read-only.",
  args: {
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    return runArtex("list_constraints", {}, context.directory, args.program, "planner")
  },
})
