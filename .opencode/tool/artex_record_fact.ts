import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Record an ARTEX exploration fact/conclusion in the target graph. Declare source and confidence; secrets are redacted automatically. Writes only the new delta.",
  args: {
    summary: tool.schema.string().describe("One-sentence conclusion"),
    detail: tool.schema.string().optional().describe("Expanded detail grounded in real execution"),
    evidence: tool.schema.string().optional().describe("Most proving output line(s), verbatim"),
    confidence: tool.schema.enum(["observed", "inferred"]).default("inferred"),
    source: tool.schema
      .enum(["target_response", "tool_output", "third_party_intel", "operator_input", "inference"])
      .default("inference"),
    outcome: tool.schema.enum(["positive", "negative", "inconclusive"]).default("positive"),
    intent_id: tool.schema.number().optional().describe("Intent id this fact came from"),
    observation_scope: tool.schema.unknown().optional().describe("Scope object for negative facts"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("record_fact", payload, context.directory, program, "worker")
  },
})
