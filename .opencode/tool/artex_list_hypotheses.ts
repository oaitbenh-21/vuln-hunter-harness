import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "List open and closed hypotheses. Read-only.",
  args: {
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    return runArtex("list_hypotheses", {}, context.directory, args.program, "worker")
  },
})
