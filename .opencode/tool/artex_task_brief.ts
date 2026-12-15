import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "ARTEX task brief: compact goals, open intents, recent facts/findings, open hypotheses, hints and constraints. Read-only.",
  args: {
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    return runArtex("task_brief", {}, context.directory, args.program, "worker")
  },
})
