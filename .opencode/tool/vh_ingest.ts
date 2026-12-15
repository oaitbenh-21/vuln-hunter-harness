import { tool } from "@opencode-ai/plugin"
import { runVh, withProgram } from "../lib/vh_exec"

export default tool({
  description:
    "Record a candidate finding through the engine. The file must be a JSON finding (or list) per docs/findings-schema.md. Hunters create candidates only; they never mark a finding validated. Use '-' to pass JSON on the command's stdin is not supported here, so write the JSON to a file under results/<target>/ first.",
  args: {
    file: tool.schema.string().describe("Path to a JSON finding (or list) on disk"),
    agent: tool.schema.string().optional().describe("Agent name to attribute the finding to"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const argv = ["ingest", args.file]
    if (args.agent) argv.push("--agent", args.agent)
    return runVh([...withProgram(argv, args.program), "--json"], context.directory)
  },
})
