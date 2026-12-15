import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "Page through recorded facts newest first, optionally filtered by keyword. Read-only.",
  args: {
    limit: tool.schema.number().optional().describe("Default 20, max 100"),
    before: tool.schema.number().optional().describe("Cursor: return facts with id below this"),
    q: tool.schema.string().optional().describe("Case-insensitive summary keyword filter"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("list_facts", payload, context.directory, program, "worker")
  },
})
