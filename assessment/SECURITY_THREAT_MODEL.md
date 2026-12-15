# Security Threat Model

Legend: **Defense** = what code defends · **Loc** = file · **Test** = coverage · **Residual** = remaining risk (Low/Med/High).

| Threat | Defense | Loc | Test | Residual |
|---|---|---|---|---|
| Malicious/misleading program docs | silence→unknown→requires-approval; contradiction detection; authorized flag | `policy.py`, `scope.py` | `test_policy.py` | Med — policy is advisory at execution (prohibited class not blocked) |
| Prompt injection from target responses | redaction of evidence; agents told to treat target output as data | `redact.ts`, `utils.redact_secrets`, `buildAgentPrompt` | `test_redact.py`, `web/tests/engine.test.ts` | **High** — no dedicated prompt-injection defense; target-controlled text reaches the LLM |
| Malicious HTML/JS in collected evidence | evidence stored as text; `redact_secrets` (regex) only | `storage.py`, `redact.ts` | partial | Med — regex redaction, not robust HTML/JS sanitization |
| Compromised/misbehaving agent | tool allow-list (`--allowedTools`), `dontAsk`, path-scoped Write/Edit | `agent-runner.ts` | `web/tests/engine.test.ts` | Low–Med — agent can still run `Bash(python3 scripts/vh:*)` |
| Unauthorized tool execution | `Bash(python3 scripts/vh:*)` allow-list, no shell | `agent-runner.ts`, `exec.ts` | `engine.test.ts` | Low — prefix-glob escape is theoretical |
| Scope expansion | fail-closed `scope.check`; exclusions first; private-IP block | `scope.py` | `test_scope.py` | Low |
| DNS rebinding | resolve-once + pin connection | `guard.py` | `test_guard.py` | Low |
| Redirect escape | per-hop `scope.check` + egress | `http_client.py` | `test_http_client.py` | Low |
| External tool bypass | **none** (external binaries not guarded) | `recon.py`, `tools_registry.py` | none | **High** |
| Proxy bypass | `ProxyHandler({})` | `guard.py` | `test_http_client.py` | Low |
| Credential leakage | `redact_secrets` on evidence/output; `config/local.json` gitignored | `utils.py`, `redact.ts` | `test_redact.py` | Med — regex redaction is not exhaustive |
| Cross-assessment data leakage | per-target `results/<target>/`; per-assessment store | `storage.py`, `root.ts` | `test_storage.py` | Low |
| Concurrent state corruption | `Store.transaction()` (RLock), atomic writes, web mutex | `storage.py`, `assessments.ts` | `test_storage.py` | Low |
| Malicious report content | reports are files for operator review; redaction; never auto-submit | `report.py` | `test_report.py` | Low |
| Unauthorized report submission | no submission path exists | `report.py` | `test_report.py` | Low |

## Highest-risk items

1. **Prompt injection (High)** — a target-controlled response body is captured and later read by the LLM validator/reporter. There is no instruction-separation or "treat as untrusted data" enforcement beyond a prompt sentence. A malicious target could inject instructions into its own response to steer the agent.
2. **External binary bypass (High)** — `subfinder/httpx/nuclei/ffuf/…` (14 installed) execute out-of-process and do **not** pass through `guard.py`/`scope`. `recon.py` subprocesses them; their network egress is unconstrained.
3. **Policy non-enforcement at execution (Med)** — a prohibited vulnerability class is flagged by the plan/validation but not blocked by the engine.

## Mitigations already present (do not regress)

- Fail-closed scope + exclusions-first + private-IP/ipv4-mapped blocking.
- DNS pinning / TOCTOU closure.
- Proxy disablement.
- Tool/filesystem/shell permission scoping for agents.
- Transactional + atomic storage.
