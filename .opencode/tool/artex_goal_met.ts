import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Heavyweight: declare the whole task complete and mark all open goals met. Prefer prove_goal per goal unless explicitly instructed.",
  args: {
    reason: tool.schema.string().optional(),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("goal_met", payload, context.directory, program, "planner")
  },
})
