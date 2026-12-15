import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "Read a finding, prior retests, original constraints and scope for a retest session. Read-only.",
  args: {
    finding_id: tool.schema.string(),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("get_finding_retest_context", payload, context.directory, program, "retester")
  },
})
