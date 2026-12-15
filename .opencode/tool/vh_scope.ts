import { tool } from "@opencode-ai/plugin"
import { runVh, withProgram } from "../lib/vh_exec"

export default tool({
  description:
    "Read the authorized program scope through the guarded VulnHunter engine. Use action=show to list the program scope and action=check to test whether a URL is in scope before any request.",
  args: {
    action: tool.schema.enum(["show", "check"]).describe("show the program scope, or check one URL").default("show"),
    target_url: tool.schema.string().optional().describe("URL to check when action=check"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const argv = ["scope", args.action]
    if (args.action === "check" && args.target_url) argv.push(args.target_url)
    return runVh([...withProgram(argv, args.program), "--json"], context.directory)
  },
})
