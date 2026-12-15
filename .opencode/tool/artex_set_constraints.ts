import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "Register allow/deny operational constraints (self-contained, with concrete targets).",
  args: {
    constraints: tool.schema
      .array(
        tool.schema.object({
          type: tool.schema.enum(["allow", "deny"]).default("deny"),
          text: tool.schema.string(),
        }),
      ),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("set_constraints", payload, context.directory, program, "mainagent")
  },
})
