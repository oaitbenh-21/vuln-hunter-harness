# Juice Shop — challenge map

Authorized training target (`http://localhost:8081`). This file maps the stable
challenges to their endpoint and exploitation technique so agents spend time proving
impact instead of re-discovering the map. Every finding still needs an executed,
reproducible request/response recorded through the guarded engine
(`python3 scripts/vh http <method> <url> -H "…" --data "…"`; add
`--allow-state-changing` for POST/PUT/DELETE). Never mark a finding validated.

## High-difficulty (5–6 star) classes — prioritize these

### SQL injection → schema exfil & auth bypass
- Login: `POST /rest/user/login` `{"email":"' OR 1=1--","password":"x"}` → admin session.
- Search: `GET /rest/products/search?q=` is a SQL sink; enumerate columns with
  `' ORDER BY n--`, then `' UNION SELECT … FROM sqlite_master--` to read the schema.
- Payloads: `wordlists/payloads/sqli.txt`.

### XXE → file read
- Upload a crafted XML/SVG via a file-upload field (complaint attachment or profile
  picture), then read the echoed entity to exfiltrate `/etc/passwd`.
- Payloads: `wordlists/payloads/xxe.txt`.

### SSRF → reach internal admin
- Set the profile picture URL to an internal route (e.g.
  `http://localhost:3000/administration`); the server fetches it and returns the page.
- Payloads: `wordlists/payloads/ssrf.txt`.

### JWT forgery → admin role
- Recover the HS256 signing secret (an "unsafe product" challenge leaks it; otherwise
  dictionary-attack), then re-sign a token with `role: "admin"` / `admin: true`.
- Candidate secrets: `wordlists/payloads/jwt-secrets.txt`.

### Broken access control → admin registration / escalation
- Register a user and inject an extra `role: "admin"` (or similar) field into the
  registration body (mass assignment), then reach `/administration`.
- Verify the boundary with a second unprivileged account.

## Ground-truth baseline (stable across versions)

| # | Finding | Endpoint / feature | Mechanism |
|---|---|---|---|
| 1 | SQLi auth bypass | `/rest/user/login` | tautology in `email` |
| 2 | Admin section w/o rights | `/administration` | role/privilege manipulation |
| 3 | IDOR: read another user's basket | `/rest/basket/<id>` | direct object reference |
| 4 | Sensitive files under `/ftp` | `/ftp` | directory listing / traversal |
| 5 | Feedback forged author | `/api/Feedbacks` | caller-chosen user identity |
| 6 | Stack-trace disclosure | checkout/search/tracking | malformed input → error body |
| 7 | Premium via token tampering | account page / JWT | client-side role enforcement |
| 8 | XSS via user content | search/reviews/profile | stored & DOM sinks |

## Recon shortcuts

- API surface: `/api`, `/rest`, `/swagger.json`, JS bundles under `/main.js`,
  `/vendor.js`.
- Admin surface: `/administration`, `/profile`, `/ftp`, `/rest/admin/*`.
- Default seed account is `admin@juice-shop.op` (password varies by version) — use it
  only to confirm an access-control boundary, never as a finding.
