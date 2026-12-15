import { tool } from "@opencode-ai/plugin"
import { runArtex } from "../lib/artex_exec"

export default tool({
  description:
    "Register new assets/endpoints/fingerprints/services in the ARTEX asset graph. Deduplicated by (type, value).",
  args: {
    assets: tool.schema
      .array(
        tool.schema.object({
          type: tool.schema.string().optional(),
          value: tool.schema.string().optional(),
          host: tool.schema.string().optional(),
          url: tool.schema.string().optional(),
          props: tool.schema.unknown().optional(),
          notes: tool.schema.string().optional(),
        }),
      )
      .describe("Asset objects to insert"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const { program, ...payload } = args
    return runArtex("insert_assets", payload, context.directory, program, "worker")
  },
})
