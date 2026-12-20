import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "List recorded validation decisions newest first. Read-only.",
  args: {
    limit: tool.schema.number().optional().describe("Default 50, max 200"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("list_validations", payload, context.directory, program, "validator")
  },
})
