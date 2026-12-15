import test from "node:test";
import assert from "node:assert/strict";
import { safeSlug, safeResolve, PathSecurityError } from "../lib/engine/root";
import { redact, redactObject } from "../lib/engine/redact";
import { parseFrontmatter } from "../lib/engine/frontmatter";
import { buildArgs, EngineError, parseJsonOutput, runEngine } from "../lib/engine/exec";
import {
  AgentRunnerError,
  CLAUDE_ALLOWED_TOOLS,
  CLAUDE_DISALLOWED_TOOLS,
  buildClaudeArgs,
  listKnownAgents,
  validateAgentName,
} from "../lib/engine/agent-runner";

test("safeSlug accepts valid identifiers", () => {
  assert.equal(safeSlug("target"), "target");
  assert.equal(safeSlug("My-Program.2"), "my-program.2");
});

test("safeSlug rejects traversal and separators", () => {
  assert.throws(() => safeSlug("../etc"), PathSecurityError);
  assert.throws(() => safeSlug("a/b"), PathSecurityError);
  assert.throws(() => safeSlug("a b"), PathSecurityError);
});

test("safeResolve keeps paths inside root", () => {
  assert.ok(safeResolve("programs/target").endsWith("programs/target"));
});

test("safeResolve rejects escapes", () => {
  assert.throws(() => safeResolve("../etc/passwd"), PathSecurityError);
  assert.throws(() => safeResolve("/etc/passwd"), PathSecurityError);
});

test("redact masks authorization header", () => {
  const out = redact("Authorization: Bearer abcdefghijklmnop");
  assert.ok(!out.includes("abcdefghijklmnop"));
  assert.ok(out.includes("<redacted>"));
});

test("redactObject recurses into objects", () => {
  const out = redactObject({ headers: { authorization: "Bearer secret12345" }, ok: "keep" });
  assert.ok(!JSON.stringify(out).includes("secret12345"));
});

test("parseFrontmatter reads attributes and tools", () => {
  const raw = "---\nname: recon\ndescription: d\nmode: all\ntools:\n  read: true\n  write: false\n---\n# body";
  const { attrs, tools, body } = parseFrontmatter(raw);
  assert.equal(attrs.name, "recon");
  assert.equal(attrs.mode, "all");
  assert.equal(tools.read, true);
  assert.equal(tools.write, false);
  assert.ok(body.includes("# body"));
});

test("buildArgs constructs the scope command", () => {
  assert.deepEqual(buildArgs({ kind: "scopeShow", target: "target" }), [
    "scripts/vh",
    "scope",
    "show",
    "--target",
    "target",
    "--json",
  ]);
});

test("buildArgs rejects non-http URLs", () => {
  assert.throws(() => buildArgs({ kind: "scopeCheck", target: "t", url: "javascript:alert(1)" }), EngineError);
  assert.throws(() => buildArgs({ kind: "scopeCheck", target: "t", url: "not a url" }), EngineError);
});

test("parseJsonOutput extracts a JSON object from mixed output", () => {
  const result = parseJsonOutput<{ allowed: boolean }>({
    command: "x",
    exitCode: 0,
    stdout: 'debug line\n{"allowed": true}\n',
    stderr: "",
    timedOut: false,
    aborted: false,
    durationMs: 1,
  });
  assert.deepEqual(result, { allowed: true });
});

test("validateAgentName accepts canonical names and rejects invalid ones", () => {
  assert.equal(validateAgentName("worker"), "worker");
  assert.equal(validateAgentName("planner"), "planner");
  assert.throws(() => validateAgentName("../etc"), AgentRunnerError);
  assert.throws(() => validateAgentName("has space"), AgentRunnerError);
  assert.throws(() => validateAgentName(""), AgentRunnerError);
});

test("buildClaudeArgs launches claude.sh headlessly with an allowlisted tool set", () => {
  const args = buildClaudeArgs("worker", "Check the graph");
  assert.ok(args.includes("--print"));
  assert.ok(args.includes("--no-session-persistence"));
  assert.equal(args[args.indexOf("--agent") + 1], "worker");
  assert.equal(args[args.indexOf("--permission-mode") + 1], "dontAsk");
  assert.equal(args[args.indexOf("--allowedTools") + 1], CLAUDE_ALLOWED_TOOLS);
  assert.ok(CLAUDE_ALLOWED_TOOLS.includes("Bash(python3 scripts/vh:*)"));
  assert.ok(!CLAUDE_ALLOWED_TOOLS.includes("Bash(curl"));
  // Engine immutability: agents may write only under results/ and never touch the
  // engine, scope, config, or agent contracts.
  assert.equal(args[args.indexOf("--disallowedTools") + 1], CLAUDE_DISALLOWED_TOOLS);
  assert.ok(CLAUDE_ALLOWED_TOOLS.includes("Write(results/**)"));
  assert.ok(CLAUDE_ALLOWED_TOOLS.includes("Edit(results/**)"));
  assert.ok(!CLAUDE_ALLOWED_TOOLS.split(",").includes("Write"));
  assert.ok(!CLAUDE_ALLOWED_TOOLS.split(",").includes("Edit"));
  assert.ok(CLAUDE_DISALLOWED_TOOLS.includes("Write(scripts/**)"));
  assert.ok(CLAUDE_DISALLOWED_TOOLS.includes("Edit(programs/**)"));
  assert.ok(CLAUDE_DISALLOWED_TOOLS.includes("Edit(config/**)"));
  assert.equal(args[args.length - 1], "Check the graph");
  assert.throws(() => buildClaudeArgs("worker", "   "), AgentRunnerError);
});

test("listKnownAgents contains the ARTEX-derived specialists", async () => {
  const agents = await listKnownAgents();
  for (const name of ["auto", "goals", "mainagent", "pentest", "planner", "reporter", "retester", "worker"]) {
    assert.ok(agents.includes(name), `expected ${name} in agents/`);
  }
});

test("runEngine stops before launch when the signal is already aborted", async () => {
  const controller = new AbortController();
  controller.abort();
  const result = await runEngine({ kind: "plan", target: "target" }, undefined, controller.signal);
  assert.equal(result.aborted, true);
  assert.equal(result.timedOut, false);
  assert.equal(result.stdout, "");
});
