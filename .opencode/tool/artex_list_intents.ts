import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "List exploration intents, optionally filtered by state (open/running/done/blocked/exhausted/paused). Read-only.",
  args: {
    state: tool.schema.string().optional(),
    limit: tool.schema.number().optional().describe("Default 50, max 200"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("list_intents", payload, context.directory, program, "planner")
  },
})
