import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "ARTEX graph overview: task scope/authorization, goals, intents, recent facts, findings, assets, coverage, hypotheses, hints and constraints. Read-only.",
  args: {
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    return runArtex("graph_overview", {}, context.directory, args.program, "planner")
  },
})
