# Payload wordlists

Curated injection/exploitation payloads for the classes behind high-difficulty web
challenges (Juice Shop 5–6 star and equivalent): SQL injection, XXE, SSRF, path
traversal, XSS and JWT forgery.

## Files

| File | Class | Typical use |
|---|---|---|
| `sqli.txt` | SQL injection | auth bypass, ORDER BY enumeration, UNION schema/data exfil |
| `xxe.txt` | XML external entity | file read via uploaded XML/SVG, blind OOB |
| `ssrf.txt` | server-side request forgery | internal URL fetch (profile image, import, webhook) |
| `lfi.txt` | path traversal / LFI | read server files, null-byte bypasses |
| `jwt-secrets.txt` | JWT forgery | HMAC secret candidates for re-signing |
| `xss.txt` | cross-site scripting | reflected/stored/DOM payloads |
| `deserialization.txt` | insecure deserialization | node-serialize / PHP unserialize / pickle gadgets |
| `prototype-pollution.txt` | prototype pollution | `__proto__` / `constructor.prototype` merge keys |

## Usage

Agents send payloads through the guarded engine, never via raw `curl`:

```bash
python3 scripts/vh http POST http://target/rest/user/login \
  -H "Content-Type: application/json" \
  --data '{"email":"PAYLOAD","password":"x"}' \
  --allow-state-changing
```

`--allow-state-changing` is required for any state-changing method (POST/PUT/DELETE).
Substitute the per-class payload into the correct field/body position; do not blanket
spray every payload against every parameter — pick the class the endpoint matches and
prove impact with a reproducible request/response.
