# Assessment Plan

| Priority | Phase | Agent | Status | Task | Command |
|---|---|---|---|---|---|
| 1 | 0-scope | `planner` | pending | Confirm authorization, scope and rate limits in programs/<target>/. | `python3 scripts/vh scope show` |
| 1 | 1-recon | `recon` | pending | Enumerate passive subdomains and probe live HTTP services. | `python3 scripts/vh recon --active` |
| 1 | 7-review | `code_review` | pending | Independently validate every candidate finding with the 7-question gate. | `python3 scripts/vh review --all` |
| 2 | 2-surface | `planner` | pending | Fingerprint live assets and rank the attack surface (API, GraphQL, auth, uploads). | `python3 scripts/vh fingerprint --all` |
| 2 | 3-hardening | `misconfiguration` | pending | Check security headers, CORS, cookies and TLS on live HTTPS assets. | `python3 scripts/vh misconfig --all` |
| 2 | 5-api | `api_hunter` | pending | Fetch OpenAPI/Swagger and review auth, BOLA and mass-assignment surfaces. | `python3 scripts/vh api --all` |
| 2 | 6-web | `web_hunter` | pending | Hypothesis-driven web testing: XSS, IDOR, access control, SSRF, logic flaws. | `python3 scripts/vh web --all` |
| 2 | 8-report | `reports` | pending | Write submission-ready reports for validated findings. | `python3 scripts/vh report --all --min-severity low` |
