import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Record a retest verdict. reproduced/fixed require a negative_control; inconclusive states what blocked verification.",
  args: {
    finding_id: tool.schema.string(),
    verdict: tool.schema.enum(["reproduced", "fixed", "inconclusive"]),
    summary: tool.schema.string(),
    evidence: tool.schema.unknown(),
    negative_control: tool.schema.unknown().optional(),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("record_finding_retest_result", payload, context.directory, program, "retester")
  },
})
