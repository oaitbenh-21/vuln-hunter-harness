# Architecture Assessment & Execution-Path Trace

## 1. Layering (accurate)

```
[operator] → web (Next.js) → lib/engine/* → execFile(scripts/vh …)  [argv allow-list, no shell]
                                        ↘ Python engine → guard → network
[operator] → web assessments → runClaudeAgent → claude.sh --print --agent <n>  [headless LLM]
                                 ↘ agents/*.md contract → Bash(python3 scripts/vh …) → engine → network
```

Two independent execution paths:
1. **Deterministic engine path** — the web and CLI invoke `scripts/vh` subcommands. Every HTTP byte goes through `HttpClient` → `guard`. Fully traced and tested.
2. **LLM agent path** — the web launches headless `claude.sh --agent <n>`, which reads `agents/<n>.md` and calls `Bash(python3 scripts/vh …)`/`Read`/`Write`/`Edit`/`TodoWrite`. The agent's *instructions* route it through the engine, but the agent's *choices* are not mechanically constrained beyond the tool allow-list.

## 2. Trace: deterministic finding → report

`vh misconfig` → `misconfig.analyze` → `HttpClient.get` (scope.check → egress → pinned connect) → `Finding` → `store.save_findings` → `vh validate` → `validation.validate_finding` → `artex record_validation` → `vh report` → `report.render_finding` (confirmed-only).

✅ This path is connected and unit-tested at each stage (147 Python tests). No broken link found.

## 3. Trace: strategy → execution (PARTIAL)

`vh strategy generate` → `strategy.generate_strategy` → `artex write_test_plan` → `strategy.json` → dashboard. ✅

But the *consumption* of the plan is **not enforced**: the agent contracts say "read `challenges.md`/wordlists", but no code injects the generated `test_plan` into the agent's run, and no code prevents an agent from testing a class that the plan marked `requires_approval`. The plan is advisory.

## 4. Trace: independent validation → report (PARTIAL)

`validation.py` + `validator` agent + `record_validation` → `validations` graph key → `finding.status = validated`. ✅ The deterministic path works and is tested.

But the **validator LLM agent itself was not run end-to-end** (headless `claude.sh --agent validator` not executed in this assessment). The deterministic `validation.py` is verified; the agent's ability to *apply judgment* (benign-explanation, expected-vs-actual reasoning) over real evidence is **not independently verified**.

## 5. Missing connections / features that only work manually

| Gap | Effect |
|---|---|
| `test_plan` (strategy) not injected into agent runs | plan is display-only; agents re-derive hypotheses themselves |
| Policy eligibility not enforced before execution | prohibited classes are only *flagged*, never *blocked* |
| `policy`/`strategy` not wired into `startAssessment` | assessments can start without a compliance report |
| Validator agent not on the `passive`/`standard`/`deep` path as an enforced step | validation runs only if the operator/agent calls it |
| External binaries not through guard | recon bypasses scope/egress enforcement |
| No OS egress firewall | in-process guard is the only network boundary |

## 6. Headless-execution risks

- Agents run `--permission-mode dontAsk` (auto-deny) + `--print` (one-shot). They cannot ask mid-run; a question surfaces only in captured stdout after the step. (`buildAgentPrompt` documents this.)
- `Bash(python3 scripts/vh:*)` is a prefix allow-list; the `*` suffix is the containment, but a shell-metacharacter escape is a theoretical concern (not demonstrated) — the real defense is that `scripts/vh` itself never executes a shell.
- `Write/Edit` are path-scoped to `results/**` and explicitly denied on `scripts/`, `programs/`, `config/`, `agents/`, `.claude/` — this is the engine-immutability guarantee.

## 7. Verification of "agents actually invoke tools"

- Tool layer (`artex.py` `ArtexTools.call`) is real and unit-tested (`tests/test_artex.py`).
- CLI integration is real and exercised (`test_validation.py`, `test_strategy.py` round-trips).
- A full **headless agent run** (LLM actually calling `record_finding` → `record_validation` → report) is **not executed in this assessment** and is therefore **not independently verified**. The contracts and tools exist and are individually tested; the end-to-end agent loop is untested.
