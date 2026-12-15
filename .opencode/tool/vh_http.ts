import { tool } from "@opencode-ai/plugin"
import { runVh, withProgram } from "../lib/vh_exec"

export default tool({
  description:
    "Send one scope-guarded HTTP request through the VulnHunter engine. Enforces authorization, scope, rate limits, retries and audit logging. State-changing methods are refused unless allow_state_changing is explicitly true and the program permits them. Never use a raw curl/HTTP client against a target.",
  args: {
    method: tool.schema.enum(["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"]).default("GET"),
    url: tool.schema.string().describe("Absolute in-scope target URL"),
    headers: tool.schema.array(tool.schema.string()).optional().describe("Header lines like 'Name: value'"),
    data: tool.schema.string().optional().describe("Request body"),
    allow_state_changing: tool.schema.boolean().optional().default(false).describe("Permit state-changing methods when the program allows them"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const argv = ["http", args.method, args.url]
    for (const h of args.headers ?? []) argv.push("-H", h)
    if (args.data !== undefined) argv.push("--data", args.data)
    if (args.allow_state_changing) argv.push("--allow-state-changing")
    return runVh([...withProgram(argv, args.program), "--json"], context.directory)
  },
})
