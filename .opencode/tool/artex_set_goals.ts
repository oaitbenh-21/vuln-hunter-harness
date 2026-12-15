import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "Add or update the task's final verifiable goals.",
  args: {
    goals: tool.schema
      .array(
        tool.schema.object({
          text: tool.schema.string(),
          vulnclass: tool.schema.string().optional(),
        }),
      )
      .describe("Goals to register"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("set_goals", payload, context.directory, program, "planner")
  },
})
