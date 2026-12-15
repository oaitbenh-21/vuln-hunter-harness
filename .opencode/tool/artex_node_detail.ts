import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "Show the full record for a graph node id (goal, intent, fact, finding, asset, coverage, hypothesis, hint). Read-only.",
  args: {
    id: tool.schema.number().describe("Node id"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("node_detail", payload, context.directory, program, "worker")
  },
})
