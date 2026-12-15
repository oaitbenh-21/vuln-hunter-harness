import { tool } from "@opencode-ai/plugin"
import { runVh, withProgram } from "../lib/vh_exec"

export default tool({
  description: "Update one assessment plan task's status, optionally with a note, so progress is tracked across sessions.",
  args: {
    task_id: tool.schema.string().describe("Plan task id"),
    status: tool.schema.enum(["pending", "in_progress", "done", "skipped", "blocked"]),
    notes: tool.schema.string().optional().describe("Short reason or progress note"),
    program: tool.schema.string().optional().describe("Program directory name under programs/"),
  },
  async execute(args, context) {
    const argv = ["task", args.task_id, args.status]
    if (args.notes) argv.push("--notes", args.notes)
    return runVh([...withProgram(argv, args.program), "--json"], context.directory)
  },
})
