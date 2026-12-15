import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Record a discovery/coverage artifact for an asset before declaring a route space exhausted (wordlist run, nested paths, parameters, method matrix, static docs/JS review).",
  args: {
    asset_id: tool.schema.number().optional().describe("Asset node id"),
    discovery_artifact: tool.schema.unknown().describe("Coverage artifact object"),
    notes: tool.schema.string().optional(),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("record_coverage", payload, context.directory, program, "worker")
  },
})
