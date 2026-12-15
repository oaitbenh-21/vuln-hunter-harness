import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "Create or update a hypothesis with status and evidence.",
  args: {
    statement: tool.schema.string().optional(),
    status: tool.schema.enum(["open", "proven", "refuted", "closed"]).default("open"),
    evidence: tool.schema.string().optional(),
    hypothesis_id: tool.schema.number().optional(),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("upsert_hypothesis", payload, context.directory, program, "worker")
  },
})
