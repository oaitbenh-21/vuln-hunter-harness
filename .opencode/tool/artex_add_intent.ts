import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Add exploration intents (at most 4 per call). Deduplicated against open/running/paused intents with the same normalized summary.",
  args: {
    intents: tool.schema
      .array(
        tool.schema.object({
          summary: tool.schema.string(),
          asset_ids: tool.schema.array(tool.schema.number()).optional(),
          parent_ids: tool.schema.array(tool.schema.number()).optional(),
          priority: tool.schema.number().optional(),
        }),
      )
      .describe("Intents to add"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("add_intent", payload, context.directory, program, "planner")
  },
})
