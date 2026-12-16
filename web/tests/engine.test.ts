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
  CLAUDE_SETTING_SOURCES,
  buildAgentArgs,
  buildClaudeArgs,
  buildClaudeEnv,
  buildOpencodeArgs,
  categorizeCatalogModels,
  describeRuntimeCommand,
  listKnownAgents,
  normalizeRuntime,
  resolveRuntime,
  validateAgentName,
  validateModelId,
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

test("buildClaudeArgs launches models/claude_local headlessly with an allowlisted tool set and full harness", () => {
  const args = buildClaudeArgs("worker", "Check the graph");
  assert.ok(args.includes("--print"));
  assert.ok(args.includes("--no-session-persistence"));
  assert.equal(args[args.indexOf("--agent") + 1], "worker");
  assert.equal(args[args.indexOf("--permission-mode") + 1], "dontAsk");
  assert.equal(args[args.indexOf("--setting-sources") + 1], CLAUDE_SETTING_SOURCES);
  assert.equal(CLAUDE_SETTING_SOURCES, "project,local");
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

test("listKnownAgents contains every agent in agents/ including validator", async () => {
  const agents = await listKnownAgents();
  for (const name of ["auto", "goals", "mainagent", "pentest", "planner", "reporter", "retester", "validator", "worker"]) {
    assert.ok(agents.includes(name), `expected ${name} in agents/`);
  }
});

test("normalizeRuntime accepts opencode/claude and the legacy claude.sh label", () => {
  assert.equal(normalizeRuntime("opencode"), "opencode");
  assert.equal(normalizeRuntime(" Claude "), "claude");
  assert.equal(normalizeRuntime("claude.sh"), "claude");
  assert.equal(normalizeRuntime("./claude.sh"), "claude");
  assert.equal(normalizeRuntime("claude_local"), "claude");
  assert.equal(normalizeRuntime("./models/claude_local"), "claude");
  assert.equal(normalizeRuntime("bogus"), undefined);
  assert.equal(normalizeRuntime(undefined), undefined);
});

test("resolveRuntime prefers per-run choice, then configured default, then opencode", () => {
  assert.equal(resolveRuntime("claude", "opencode"), "claude");
  assert.equal(resolveRuntime(undefined, "claude"), "claude");
  assert.equal(resolveRuntime("bogus", "bogus"), "opencode");
});

test("buildOpencodeArgs launches opencode run headlessly with an optional model", () => {
  const args = buildOpencodeArgs("worker", "Check the graph");
  assert.equal(args[0], "run");
  assert.equal(args[args.indexOf("--agent") + 1], "worker");
  assert.ok(!args.includes("--model"));
  assert.equal(args[args.length - 1], "Check the graph");

  const withModel = buildOpencodeArgs("worker", "Check the graph", "opencode/muse-ember-1.1-free");
  assert.equal(withModel[withModel.indexOf("--model") + 1], "opencode/muse-ember-1.1-free");
  assert.throws(() => buildOpencodeArgs("worker", "   "), AgentRunnerError);
  assert.throws(() => buildOpencodeArgs("worker", "x", "bad model id"), AgentRunnerError);
});

test("buildAgentArgs dispatches by runtime and describeRuntimeCommand labels both", () => {
  assert.deepEqual(buildAgentArgs("claude", "worker", "hi"), buildClaudeArgs("worker", "hi"));
  assert.equal(buildAgentArgs("opencode", "worker", "hi")[0], "run");
  assert.equal(describeRuntimeCommand("opencode", "worker", "opencode/x"), "opencode run --agent worker --model opencode/x");
  assert.equal(describeRuntimeCommand("claude", "worker"), "./models/claude_local --print --agent worker");
  assert.equal(describeRuntimeCommand("claude", "worker", "m1"), "./models/claude_local --print --agent worker (model: m1)");
});

test("buildClaudeEnv forwards per-run model and explicit process env to models/claude_local", () => {
  assert.deepEqual(buildClaudeEnv(undefined, {}), {});
  assert.deepEqual(buildClaudeEnv("run-model", {}), { ANTHROPIC_MODEL: "run-model" });
  const env = buildClaudeEnv(undefined, {
    ANTHROPIC_BASE_URL: "https://env.example",
    ANTHROPIC_AUTH_TOKEN: "sk-env",
    ANTHROPIC_MODEL: "env-model",
  });
  assert.equal(env.ANTHROPIC_MODEL, "env-model");
  assert.equal(env.ANTHROPIC_BASE_URL, "https://env.example");
  assert.equal(env.ANTHROPIC_AUTH_TOKEN, "sk-env");
  // per-run override wins over the process model
  assert.equal(buildClaudeEnv("run-model", { ANTHROPIC_MODEL: "env-model" }).ANTHROPIC_MODEL, "run-model");
});

test("validateModelId accepts provider/model and bare claude ids, rejects spaces", () => {
  assert.equal(validateModelId("opencode/muse-ember-1.1-free"), "opencode/muse-ember-1.1-free");
  assert.equal(validateModelId("deepseek-v4-pro[1m]"), "deepseek-v4-pro[1m]");
  assert.equal(validateModelId("ollama-cloud/deepseek-v4-pro:0813"), "ollama-cloud/deepseek-v4-pro:0813");
  assert.equal(validateModelId(""), undefined);
  assert.equal(validateModelId(undefined), undefined);
  assert.throws(() => validateModelId("has space"), AgentRunnerError);
  assert.throws(() => validateModelId("../etc"), AgentRunnerError);
});

test("categorizeCatalogModels groups OpenCode free, all Gemini, and all Codex", () => {
  const catalog = {
    opencode: {
      models: {
        "muse-ember-1.1-free": { name: "Muse Ember 1.1 Free", cost: { input: 0, output: 0 } },
        "gpt-5.3-codex": { name: "GPT-5.3 Codex", cost: { input: 1.75, output: 14 } },
        "gemini-3.5-flash": { name: "Gemini 3.5 Flash", cost: { input: 1.5, output: 9 } },
        "paid-model": { name: "Paid", cost: { input: 1, output: 2 } },
      },
    },
    google: {
      models: {
        "gemini-2.5-pro": { name: "Gemini 2.5 Pro" },
        "gemma-4-31b-it": { name: "Gemma 4 31B IT" },
      },
    },
    "google-vertex": {
      models: {
        "gemini-3.8-flash": { name: "Gemini 3.8 Flash" },
        "claude-opus-4-8@default": { name: "Claude Opus 4.8" },
      },
    },
    openai: { models: { "gpt-5.3-codex": { name: "GPT-5.3 Codex" }, "gpt-5.5": { name: "GPT-5.5" } } },
    "github-copilot": { models: { "gpt-5.3-codex": { name: "GPT-5.3 Codex" } } },
    azure: { models: { "gpt-5.1-codex-max": { name: "GPT-5.1 Codex Max" } } },
    // Reseller duplicates must not leak into the dashboard groups.
    kilo: { models: { "google/gemini-2.5-pro": { name: "Gemini 2.5 Pro" }, "openai/gpt-5.3-codex": { name: "GPT-5.3 Codex" } } },
  };
  const groups = categorizeCatalogModels(catalog, ["opencode/muse-ember-1.1-free", "ollama-cloud/beam"]);
  assert.deepEqual(groups.free.map((m) => m.id), ["opencode/muse-ember-1.1-free"]);
  assert.equal(groups.free[0]!.available, true);
  assert.equal(groups.free[0]!.name, "Muse Ember 1.1 Free");
  assert.deepEqual(
    groups.gemini.map((m) => m.id),
    ["google-vertex/gemini-3.8-flash", "google/gemini-2.5-pro", "opencode/gemini-3.5-flash"],
  );
  assert.ok(groups.gemini.every((m) => m.available === false));
  assert.deepEqual(
    groups.codex.map((m) => m.id),
    ["azure/gpt-5.1-codex-max", "github-copilot/gpt-5.3-codex", "openai/gpt-5.3-codex", "opencode/gpt-5.3-codex"],
  );
  // Missing providers / empty catalog are fail-soft.
  assert.deepEqual(categorizeCatalogModels({}, []), { free: [], gemini: [], codex: [] });
});

test("runEngine stops before launch when the signal is already aborted", async () => {
  const controller = new AbortController();
  controller.abort();
  const result = await runEngine({ kind: "plan", target: "target" }, undefined, controller.signal);
  assert.equal(result.aborted, true);
  assert.equal(result.timedOut, false);
  assert.equal(result.stdout, "");
});
