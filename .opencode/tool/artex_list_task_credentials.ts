import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "List saved test-credential metadata (secrets omitted). Read-only.",
  args: {
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    return runArtex("list_task_credentials", {}, context.directory, args.program, "worker")
  },
})
