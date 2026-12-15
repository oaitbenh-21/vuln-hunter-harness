import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Mark a goal met with valid evidence. Requires an observed tool_output/operator_input fact or a validated finding; target_response facts and unvalidated findings are refused.",
  args: {
    goal_id: tool.schema.number().describe("Goal node id"),
    evidence_id: tool.schema.number().describe("Fact or finding node id"),
    reason: tool.schema.string().optional().describe("Why this evidence proves the goal"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("prove_goal", payload, context.directory, program, "planner")
  },
})
