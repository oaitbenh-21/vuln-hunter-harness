import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description: "List or search registered assets. Set untested=true to list assets with no coverage. Read-only.",
  args: {
    q: tool.schema.string().optional().describe("Keyword filter over type/value/host/url/notes"),
    type: tool.schema.string().optional().describe("Filter by asset type"),
    untested: tool.schema.boolean().optional().describe("Only assets with no recorded coverage"),
    limit: tool.schema.number().optional().describe("Default 100, max 500"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("list_assets", payload, context.directory, program, "worker")
  },
})
