# CLAUDE.md

VulnHunter is a modular, scope-aware bug bounty research harness: a coordinated
multi-agent system for planning authorized security assessments, running controlled
reconnaissance, discovering web/API attack surfaces, validating findings, and
producing submission-ready reports. A Next.js control panel (`web/`) is the
operator-facing control plane; a dependency-free Python engine (`scripts/vh`) is
the execution layer. Nothing is ever submitted, messaged, or filed externally.

> **Use only against systems you are authorized to test.** The engine refuses to
> send any request until `authorized: true` is set in `programs/<target>/scope.md`
> and you can point to real written permission.

## The one rule that overrides everything

1. Read `programs/<target>/scope.md`. If `authorized` is not `true`, stop and say so.
2. Every outbound request goes through the guarded engine (`python3 scripts/vh …`),
   never through a hand-rolled `curl` against an in-scope or out-of-scope host.
3. Never perform destructive, state-changing, or resource-exhaustion actions.
4. Redact secrets and personal data from all evidence, logs, and reports.

The engine enforces (1)–(2) mechanically; (3)–(4) are policy you must uphold.

## Layout

```
agents/               canonical agent specs (single source of truth)
.opencode/agents/     native OpenCode agents (generated: make sync)
.claude/agents/       Claude Code subagents (thin wrappers over agents/)
.claude/commands/     Claude Code slash commands
.claude/skills/       project-local skills
scripts/vulnhunter/   Python engine (stdlib-only) + scripts/vh CLI
scripts/sync_agents.py  regenerates .opencode/agents from agents/
web/                  Next.js control panel (app/, lib/, components/, …)
programs/<target>/    scope.md, out_of_scope.md, program.md, rules.md
results/<target>/     reconnaissance/, endpoints/, vulnerabilities/, evidence/, reports/
tools/                MCP integration layers + CLI tool registry docs
wordlists/            curated discovery lists
tests/                Python (unittest) suite; TS tests live in web/tests/
docs/                 agent contract, findings schema, tooling, integrations
```

## Commands

```bash
make tools                 # which external tools are installed
python3 scripts/vh scope show    # read the program scope (safe, read-only)
python3 scripts/vh plan          # build the assessment plan
python3 scripts/vh recon --active --domain <root>   # passive-first recon
python3 scripts/vh status         # progress summary
python3 scripts/vh report         # generate reports from validated findings
python3 scripts/vh artex list_tools   # ARTEX graph tool catalog
python3 scripts/vh artex graph_overview --program <target>

# Web control panel (from web/)
cd web && npm run dev      # development server
cd web && npm run build    # production build
```

## Agents

Nine ARTEX-style specialists are defined canonically in `agents/` (`planner`,
`goals`, `worker`, `pentest`, `mainagent`, `auto`, `validator`, `reporter`,
`retester`) and surfaced as native subagents in both `.opencode/agents/` (OpenCode) and
`.claude/agents/` (Claude Code). The `.claude/agents/*.md` files are thin,
self-contained wrappers that delegate the full contract to the canonical spec.
They use the guarded engine tools (`vh_*`) and ARTEX graph tools (`artex_*`).
Edit `agents/`, then:

```bash
make sync        # regenerate .opencode/agents
```

## Development

```bash
make test         # Python (unittest) + TypeScript (node:test, in web/)
make test-python  # python3 -m unittest discover -s tests -t .
make test-ts      # cd web && npm test
make typecheck    # cd web && npm run typecheck
make lint         # cd web && npm run lint
make build        # cd web && npm run build
```

Python tests live in `tests/test_*.py` (stdlib `unittest`, no dependencies);
TypeScript tests live in `web/tests/*.test.ts` (`node:test` via tsx).

## LLM agent runtime (OpenCode or Claude Code)

The web dashboard runs assessments and dashboard-initiated agents headlessly on
the operator-selected runtime — **OpenCode** (`opencode run --agent <name>`) or
**Claude Code** (`./models/claude_local --print --agent <name>`). The choice is made per
run in the dashboard model/runtime picker (Overview quick-run, New assessment),
with a persistent default in Settings (`llm.runtime` in `config/local.json`,
fallback `VULNHUNTER_AGENT_RUNTIME` env, then `opencode`). Claude is no longer
the hard-coded default. Models are likewise per-runtime: OpenCode takes a
`provider/model` id (`llm.opencode_model` default), Claude a bare id
(`llm.model` default, passed via `ANTHROPIC_MODEL` to `models/claude_local`).
The Claude launcher loads the repository harness (`.claude/settings.json`,
`CLAUDE.md`, `.claude/agents/`, `.claude/skills/`) via `--setting-sources
project,local` from the repo root.

Every spec in `agents/` is synced to **both** agent trees by
`scripts/sync_agents.py` (`make sync`): OpenCode reads `.opencode/agents/`
(with native `artex_*`/`vh_*` tools), Claude reads `.claude/agents/`.

In the Claude runtime:

- Invoke ARTEX graph tools via Bash:
  `python3 scripts/vh artex <tool> --program <slug> --agent <name> --args '<json>'`
- Invoke the guarded engine via Bash:
  `python3 scripts/vh <scope|http|recon|dirs|misconfig|graphql|api|findings|validate|report> --program <slug> ...`
- Never use raw `curl`/`wget` against a target; never leave the authorized scope.
- Confirmed findings are candidates only; never mark one `validated`.

## Security boundaries

- No arbitrary filesystem access; every path is resolved under the repo root.
- No arbitrary URL fetching from the panel; target URLs only reach the engine,
  which enforces scope, rate limits, retries and audit logging.
- No arbitrary shell execution from the browser; the web layer only invokes an
  argv allow-list (`lib/engine/exec.ts`).
- Tool/MCP status is derived from real `PATH`/`opencode.json` checks; nothing is
  presented as installed without confirmation.

See `AGENTS.md` for the agent-oriented contract and `docs/web-integration.md` for
the backend ↔ frontend integration map.
