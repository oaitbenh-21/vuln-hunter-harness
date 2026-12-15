import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "List recorded findings in compact form, optionally filtered by severity or status. Read-only.",
  args: {
    severity: tool.schema.string().optional(),
    status: tool.schema.string().optional(),
    limit: tool.schema.number().optional().describe("Default 200, max 500"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("list_findings", payload, context.directory, program, "worker")
  },
})
