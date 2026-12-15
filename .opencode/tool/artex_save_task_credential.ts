import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Save an authorized test credential for reuse in the engagement. The secret is never echoed in list results.",
  args: {
    name: tool.schema.string().optional(),
    username: tool.schema.string().optional(),
    secret: tool.schema.string().describe("Password/token"),
    kind: tool.schema.string().optional().describe("password | cookie | token | other"),
    target: tool.schema.string().optional(),
    notes: tool.schema.string().optional(),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("save_task_credential", payload, context.directory, program, "worker")
  },
})
