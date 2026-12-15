import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Record a confirmed candidate finding in the VulnHunter store and ARTEX graph. Requires reproducible evidence and an in-scope endpoint/asset. Always candidate status (never validated). Secrets are redacted.",
  args: {
    summary: tool.schema.string().describe("One-line finding summary/title"),
    vulnclass: tool.schema.string().optional().describe("Vulnerability class/category"),
    severity: tool.schema.enum(["critical", "high", "medium", "low", "informational"]),
    confidence: tool.schema.number().optional().describe("0.0-1.0"),
    endpoint: tool.schema.string().optional().describe("In-scope endpoint URL"),
    asset: tool.schema.string().optional().describe("Affected asset/host"),
    method: tool.schema.string().optional(),
    parameter: tool.schema.string().optional(),
    evidence: tool.schema
      .unknown()
      .describe("Reproducible evidence: request/response strings, evidence objects, or notes"),
    description: tool.schema.string().optional(),
    impact: tool.schema.string().optional(),
    measured_impact: tool.schema.string().optional().describe("Quantified attacker outcome with denominator"),
    proof_basis: tool.schema
      .enum(["executed-live", "executed-lab", "static-analysis-unexecuted"])
      .optional(),
    preconditions: tool.schema.string().optional(),
    remediation: tool.schema.string().optional(),
    reproduction: tool.schema.array(tool.schema.string()).optional(),
    references: tool.schema.array(tool.schema.string()).optional(),
    tags: tool.schema.array(tool.schema.string()).optional(),
    counterevidence: tool.schema.string().optional(),
    confidence_rationale: tool.schema.string().optional(),
    intent_id: tool.schema.number().optional(),
    finding_id: tool.schema.string().optional().describe("Existing finding id to extend with new evidence"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("report_finding", payload, context.directory, program, "worker")
  },
})
