import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Record an independent validation decision (confirmed/needs_more_evidence/false_positive/duplicate/out_of_scope/ineligible) with reasoning and evidence references. Updates the finding status; never fabricates impact.",
  args: {
    finding_id: tool.schema.string(),
    decision: tool.schema.enum([
      "confirmed",
      "needs_more_evidence",
      "false_positive",
      "duplicate",
      "out_of_scope",
      "ineligible",
    ]),
    reasoning: tool.schema.string().describe("Step-by-step reasoning a human can follow"),
    evidence_refs: tool.schema
      .array(tool.schema.string())
      .optional()
      .describe("Evidence files/ids actually inspected"),
    checks: tool.schema.array(tool.schema.unknown()).optional().describe("Per-step check results"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("record_validation", payload, context.directory, program, "validator")
  },
})
