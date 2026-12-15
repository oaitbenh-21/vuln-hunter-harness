import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "Add a strategic hint for the planner (human steering).",
  args: {
    text: tool.schema.string(),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("add_hint", payload, context.directory, program, "mainagent")
  },
})
