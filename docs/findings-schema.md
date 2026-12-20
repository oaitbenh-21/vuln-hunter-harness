# Finding Schema

The canonical finding model is defined in `scripts/vulnhunter/models.py` and
mirrored in `types/index.ts`. Findings are stored as JSON at
`results/<target>/vulnerabilities/findings.json`.

## Finding object

```json
{
  "id": "vh-<12 hex>",
  "title": "Open redirect on login",
  "category": "open-redirect",
  "severity": "medium",
  "confidence": 0.6,
  "status": "candidate",
  "asset": "example.com",
  "endpoint": "https://example.com/login",
  "method": "GET",
  "parameter": "next",
  "description": "The login endpoint reflects the next parameter in a 302.",
  "impact": "An attacker can phish credentials by redirecting to a lookalike host.",
  "observed_impact": "",
  "measured_impact": "20 of 20 crafted links redirected off-site; 0 of 20 benign controls did.",
  "proof_basis": "executed-live",
  "counterevidence": "Redirect only triggers when the victim follows a link while logged out.",
  "confidence_rationale": "Response captured live with a benign negative control.",
  "preconditions": "Victim must follow a crafted link while logged out.",
  "remediation": "Validate redirect targets against an allow-list.",
  "references": ["https://cheatsheetseries.owasp.org/cheatsheets/Unvalidated_Redirects_and_Forwards_Cheat_Sheet.html"],
  "reproduction": ["1. Visit ...", "2. Observe ..."],
  "evidence": [
    {
      "kind": "http",
      "title": "Redirect capture",
      "request": "GET /login?next=//evil.example HTTP/1.1",
      "response": "HTTP/1.1 302 Found\nLocation: //evil.example",
      "notes": "",
      "path": "",
      "captured_at": "2026-12-14T00:00:00Z",
      "id": "ev-<content hash>",
      "sha256": "<blob digest>",
      "finding_id": "vh-<12 hex>",
      "engagement": "juice-shop",
      "agent": "worker",
      "source": "vh_http",
      "classification": "sensitive",
      "redacted": true,
      "retention": "standard"
    }
  ],
  "cvss_vector": "",
  "cvss_score": 0.0,
  "agent": "worker",
  "tags": [],
  "validation": {},
  "validation_history": [],
  "created_at": "2026-12-14T00:00:00Z",
  "updated_at": "2026-12-14T00:00:00Z"
}
```

## Field notes

- `id` — deterministic (stable hash of title+asset+category), so re-ingesting the
  same finding merges rather than duplicates.
- `severity` — one of `critical | high | medium | low | informational`.
- `confidence` — 0.0 to 1.0. Hunters should be conservative; `validator` assesses.
- `observed_impact` — what the captured evidence demonstrated (distinct from
  potential worst-case `impact`).
- `measured_impact` — quantified attacker outcome with denominator and what
  defense blocked, or an explicit note of what was attempted and why it is not
  measurable. Required for validated findings.
- `proof_basis` — `executed-live`, `executed-lab`, or
  `static-analysis-unexecuted`. Only the first two can support `confirmed`.
- `counterevidence` — plausible benign/alternative explanations considered and why
  they were rejected.
- `confidence_rationale` — one-sentence justification for the confidence value.
- `status` — `candidate | needs_review | validated | rejected | duplicate | informational`.
  The `reported` state is recorded by the reports workflow, not the gate.
- `evidence[].kind` — `http | tls | dns | note | schema | screenshot`.
- `evidence[].path` — relative path to a raw artifact under `results/<target>/evidence/`.
  Keep raw bodies out of the JSON; store them as artifacts and reference them.
- Managed evidence records carry immutable `id`/`sha256` metadata and metadata
  (`finding_id`, `engagement`, `agent`, `source`, `classification`, `redacted`,
  `retention`) verified against the append-only manifest before validation/reporting.
  Redact secrets, cookies, tokens and personal data before persistence; managed
  blobs are content-addressed and read-only.
- `validation` is the latest canonical validator decision; `validation_history` is
  append-only and records every transition with its decision and evidence basis.
  `out_of_scope` and `ineligible` decisions are final and cannot be overwritten.

## Rules

- Evidence must be reproducible: a request and its observed response, or a stored
  artifact — never a description from memory.
- Redact secrets, cookies, tokens and personal data from every field before it is
  written. The engine's `redact_secrets` (Python) and `redact` (TypeScript) helpers
  do this; still verify before you hand a report to a human.
- Severity follows the CVSS 3.1 mapping in `scripts/vulnhunter/cvss.py`. Do not
  inflate severity to make a finding "more impressive".

## Canonical validation gate

`vh validate <finding-id>` (and `validate_finding` in `validation.py`) fails closed.
It requires an authorized scope, policy eligibility/approval for the finding class,
intact managed evidence when the workspace is available, concrete impact,
`measured_impact`, reproducibility, and `executed-live` or `executed-lab` proof.
`static-analysis-unexecuted` can never be `confirmed`; benign/informational findings
require an explicit non-exploitative impact basis; duplicate checks use normalized
category + endpoint + parameter. Caller-supplied status/validation fields are not
trusted during ingest or ARTEX transitions. Only the `validator` agent may record a
validation decision, and reporting re-verifies the decision and evidence integrity.
