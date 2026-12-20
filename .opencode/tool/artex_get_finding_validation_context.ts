import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Read one finding plus its scope/eligibility result, prior validations and duplicate candidates for independent review. Read-only.",
  args: {
    finding_id: tool.schema.string().describe("Finding id to review"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("get_finding_validation_context", payload, context.directory, program, "validator")
  },
})
