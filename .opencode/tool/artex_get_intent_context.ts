import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "Show one intent with its parent links, produced facts and findings. Read-only.",
  args: {
    intent_id: tool.schema.number(),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("get_intent_context", payload, context.directory, program, "worker")
  },
})
