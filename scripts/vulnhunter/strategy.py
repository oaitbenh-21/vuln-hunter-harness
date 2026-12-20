"""Bug Bounty Testing Strategy Generator.

Given a :class:`~vulnhunter.policy.ProgramPolicy` and authorized target, produce a
prioritized, hypothesis-driven testing plan. Deterministic and stdlib-only: it does
**not** emit a generic payload list to blindly execute — every test is a concrete
security hypothesis tied to an endpoint or host, with the full metadata an operator
needs to approve and later validate it.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from .models import Asset
from .policy import CONDITIONAL, PERMISSION, PROHIBITION, ProgramPolicy, UNKNOWN
from .utils import stable_id, utc_now


@dataclass
class TestSpec:
    id: str
    category: str
    endpoint: str
    why_interesting: str
    hypothesis: str
    auth_role: str
    preconditions: list[str]
    method: str
    secure_behavior: str
    vulnerable_behavior: str
    allowed_methods: list[str]
    request_budget: int
    side_effects: list[str]
    rule_refs: list[str]
    requires_approval: bool
    validation_criteria: str
    priority: int
    status: str = "proposed"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---------------------------------------------------------------------------
# Hypothesis catalog: one entry per vulnerability class. `endpoint_kind` is
# "endpoint" (tied to a concrete URL) or "host" (one test per in-scope host).
# Placeholders: {endpoint}, {host}, {param}, {role}.
# ---------------------------------------------------------------------------
CATALOG: dict[str, dict[str, Any]] = {
    "SQL injection": {
        "weight": 95,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated", "low_priv"],
        "methods": ["GET", "POST"],
        "budget": 8,
        "side_effects": ["read-only; do not modify or delete data"],
        "why": "User input reaches a database query; injection yields auth bypass or data exposure.",
        "hypothesis": "{endpoint} concatenates the {param} input into SQL without parameterization.",
        "method_text": "Send a quote/tautology in {param}; observe whether query semantics change (error, timing, result-set diff).",
        "secure": "Input is parameterized or metacharacters have no effect on the query.",
        "vulnerable": "A quote alters the query — error/timing/result-set change proves injection.",
        "validation": "The response changes in a way only possible if the query was altered (error, timing, or row-set diff).",
    },
    "NoSQL injection": {
        "weight": 90,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated", "low_priv"],
        "methods": ["POST"],
        "budget": 8,
        "side_effects": ["read-only; do not modify or delete data"],
        "why": "Operator-based payloads can bypass auth filters in document/NoSQL stores.",
        "hypothesis": "{endpoint} passes {param} into a NoSQL query without type/operator filtering.",
        "method_text": "Submit operator objects ($ne/$gt/$where) in {param}; observe auth/result changes.",
        "secure": "Input is validated or the operator syntax is inert.",
        "vulnerable": "An operator object changes the query (auth bypass or extra rows).",
        "validation": "Auth bypass or a result-set change tied to the operator, reproduced twice.",
    },
    "Cross-site scripting (XSS)": {
        "weight": 80,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated", "low_priv"],
        "methods": ["GET", "POST"],
        "budget": 6,
        "side_effects": ["no persistent change unless stored XSS — use a test account"],
        "why": "Reflected/stored input rendered as HTML executes in another user's browser.",
        "hypothesis": "{endpoint} reflects {param} into a response without encoding.",
        "method_text": "Send a harmless marker + <script>/<img onerror> in {param}; confirm reflection and context.",
        "secure": "Output is encoded/context-escaped and the marker is inert.",
        "vulnerable": "The payload renders as executable markup in the response.",
        "validation": "The marker executes in the returned DOM context (browser or DOM-sink proof).",
    },
    "Server-side request forgery (SSRF)": {
        "weight": 90,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["POST", "GET"],
        "budget": 6,
        "side_effects": ["target only in-scope/internal resources the program authorizes"],
        "why": "A server-fetched URL can reach internal/cloud metadata not exposed publicly.",
        "hypothesis": "{endpoint} fetches a caller-supplied URL server-side without allow-listing.",
        "method_text": "Point the URL at an in-scope internal route and observe whether the server fetches it.",
        "secure": "URL is validated/allow-listed and internal targets are unreachable.",
        "vulnerable": "The server fetches and returns content from an internal address.",
        "validation": "The response contains content from the internal address (not a client-side fetch).",
    },
    "XML external entity (XXE)": {
        "weight": 90,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["POST"],
        "budget": 6,
        "side_effects": ["file read is a data-exposure side effect — read only a benign file for proof"],
        "why": "An XML parser resolving external entities reads local files or hits internal hosts.",
        "hypothesis": "{endpoint} parses uploaded XML with external entities enabled.",
        "method_text": "Upload a benign XXE (e.g. file:///etc/hostname) and observe entity resolution.",
        "secure": "External entities are disabled or the entity is not resolved.",
        "vulnerable": "The entity value (e.g. hostname) appears in the response.",
        "validation": "The resolved entity value is reflected; use a low-sensitivity file for proof.",
    },
    "IDOR / broken object-level authorization": {
        "weight": 90,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["GET"],
        "budget": 8,
        "side_effects": ["read-only; use a second test account"],
        "why": "An object identifier without ownership check exposes other users' resources.",
        "hypothesis": "{endpoint} keys on {param} without verifying the caller owns the object.",
        "method_text": "Request another user's object id as a different (low-priv) account.",
        "secure": "Server verifies ownership; cross-user reads are rejected.",
        "vulnerable": "Another user's object is returned to the wrong account.",
        "validation": "A second account proves the boundary is crossed (one record is enough).",
    },
    "Broken access control": {
        "weight": 90,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["GET", "POST"],
        "budget": 8,
        "side_effects": ["read-only; do not modify admin data"],
        "why": "Privileged routes/fields may be reachable by a lower-role account.",
        "hypothesis": "{endpoint} does not enforce the required role server-side.",
        "method_text": "Access the route/field as a low-priv account and compare to the denied expectation.",
        "secure": "Server enforces the role and rejects lower-privileged access.",
        "vulnerable": "The privileged route/field is served to a lower-role account.",
        "validation": "A second, lower-privileged account reaches admin-only data/actions.",
    },
    "Path traversal / LFI": {
        "weight": 85,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated", "low_priv"],
        "methods": ["GET"],
        "budget": 6,
        "side_effects": ["read-only; read only a benign path for proof"],
        "why": "A file/URL parameter that is not path-sanitized reads server files.",
        "hypothesis": "{endpoint} uses {param} to resolve a filesystem path without normalization.",
        "method_text": "Submit ../ sequences (and encoded variants) in {param}; observe file reads.",
        "secure": "Path is normalized/allow-listed and traversal is rejected.",
        "vulnerable": "A traversal reaches a file outside the intended root.",
        "validation": "A benign file (e.g. /etc/hostname) is returned via traversal.",
    },
    "File upload": {
        "weight": 80,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["POST"],
        "budget": 6,
        "side_effects": ["uploads a file — use a harmless/own test artifact and remove if possible"],
        "why": "Unvalidated uploads can lead to stored XSS or code execution.",
        "hypothesis": "{endpoint} accepts a caller-controlled file without type/content validation.",
        "method_text": "Upload a benign dual-extension/HTML payload and observe where it is served.",
        "secure": "Content/type is validated and stored files are served safely.",
        "vulnerable": "The uploaded file is served as executable/HTML.",
        "validation": "The uploaded artifact is retrieved and rendered as active content.",
    },
    "Open redirect": {
        "weight": 55,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated"],
        "methods": ["GET"],
        "budget": 4,
        "side_effects": ["none"],
        "why": "A redirect target under caller control enables phishing.",
        "hypothesis": "{endpoint} redirects to a caller-controlled {param} without validation.",
        "method_text": "Submit an external URL in {param}; observe the redirect Location.",
        "secure": "Redirect target is validated/allow-listed.",
        "vulnerable": "The response redirects to an arbitrary external URL.",
        "validation": "The Location header points to the arbitrary URL.",
    },
    "JWT weaknesses": {
        "weight": 85,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["GET", "POST"],
        "budget": 8,
        "side_effects": ["none; forging a token for your own account only"],
        "why": "Token alg/claims may be client-trusted, enabling forgery or role escalation.",
        "hypothesis": "{endpoint} trusts a JWT whose algorithm/claims are not pinned.",
        "method_text": "Test alg:none and alg-confusion on a captured token; observe acceptance.",
        "secure": "Algorithm is pinned and signature/claims are verified.",
        "vulnerable": "A modified/unsigned token is accepted.",
        "validation": "A modified token (e.g. alg:none) is accepted where the original-format token works.",
    },
    "Command injection": {
        "weight": 95,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["GET", "POST"],
        "budget": 6,
        "side_effects": ["executes a command — use only a harmless id/echo proof, never destructive"],
        "why": "Input reaching a shell/exec sink runs arbitrary commands.",
        "hypothesis": "{endpoint} passes {param} to a shell/exec without sanitization.",
        "method_text": "Inject a harmless command separator + id/echo; observe execution.",
        "secure": "Input is not interpreted by a shell (or is strictly validated).",
        "vulnerable": "The injected command's output appears in the response.",
        "validation": "The command output (e.g. id) is reflected — no destructive command.",
    },
    "SSTI": {
        "weight": 90,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["GET", "POST"],
        "budget": 6,
        "side_effects": ["read-only; use a harmless expression for proof"],
        "why": "A template engine evaluating caller input can reach code execution.",
        "hypothesis": "{endpoint} renders {param} through a template engine without escaping.",
        "method_text": "Submit a harmless template expression in {param}; observe evaluation.",
        "secure": "Input is escaped/not evaluated as a template.",
        "vulnerable": "The template expression is evaluated server-side.",
        "validation": "The evaluated expression output is reflected (harmless expression only).",
    },
    "Deserialization": {
        "weight": 90,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["POST"],
        "budget": 6,
        "side_effects": ["may execute code — use only a harmless probe, never a destructive gadget"],
        "why": "Untrusted serialized input deserialized server-side can run arbitrary code.",
        "hypothesis": "{endpoint} deserializes a caller-supplied object without a safe allow-list.",
        "method_text": "Send a harmless gadget/probe and observe deserialization behaviour.",
        "secure": "Deserialization is type-allow-listed or disabled.",
        "vulnerable": "The probe is deserialized (side effect/error reveals the sink).",
        "validation": "The deserialization side effect is observed without a destructive gadget.",
    },
    "Prototype pollution": {
        "weight": 80,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["POST", "PUT"],
        "budget": 6,
        "side_effects": ["may alter server state — use a harmless flag and restore"],
        "why": "A merge/deep-extend sink on JSON can pollute Object.prototype.",
        "hypothesis": "{endpoint} deep-merges caller JSON into objects without key filtering.",
        "method_text": "Submit __proto__/constructor.prototype keys; observe behaviour change.",
        "secure": "Keys are filtered or merge is not deep.",
        "vulnerable": "A polluted flag changes observable behaviour.",
        "validation": "The polluted flag is reflected in behaviour and reversible.",
    },
    "CSRF": {
        "weight": 65,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["POST"],
        "budget": 4,
        "side_effects": ["may trigger a state change — use a reversible action on a test account"],
        "why": "A state-changing request without a CSRF token can be forged cross-site.",
        "hypothesis": "{endpoint} performs a state change without a CSRF token.",
        "method_text": "Replay the state-changing request without the CSRF token; observe success.",
        "secure": "A valid CSRF token is required and enforced.",
        "vulnerable": "The request succeeds without a CSRF token.",
        "validation": "The state change succeeds without the token (reversible, test account).",
    },
    "Information disclosure": {
        "weight": 40,
        "endpoint_kind": "host",
        "auth_roles": ["unauthenticated"],
        "methods": ["GET"],
        "budget": 4,
        "side_effects": ["none"],
        "why": "Error pages/headers/config may leak versions, paths or internals.",
        "hypothesis": "{host} discloses internal detail in errors, headers or static files.",
        "method_text": "Request common paths and malformed inputs; inspect responses for leaks.",
        "secure": "Responses are generic and leak no internals.",
        "vulnerable": "Stack traces/versions/paths appear in responses.",
        "validation": "A leaked artifact (stack trace, version, path) is captured.",
    },
    "Security misconfiguration / headers": {
        "weight": 45,
        "endpoint_kind": "host",
        "auth_roles": ["unauthenticated"],
        "methods": ["GET"],
        "budget": 4,
        "side_effects": ["none"],
        "why": "Missing security headers weaken defense-in-depth.",
        "hypothesis": "{host} omits or mis-sets security headers (HSTS/CSP/X-Frame-Options).",
        "method_text": "Inspect response headers against the expected set.",
        "secure": "Expected headers are present and correct.",
        "vulnerable": "Security-relevant headers are missing/misconfigured.",
        "validation": "A specific missing/mis-set header is recorded.",
    },
    "Authentication bypass": {
        "weight": 96,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated", "low_priv"],
        "methods": ["GET", "POST"],
        "budget": 6,
        "side_effects": ["read-only; do not trigger irreversible account changes"],
        "why": "Skipping login, session validation or MFA gives direct account/admin access.",
        "hypothesis": "{endpoint} performs a protected action without a valid authentication or verification step.",
        "method_text": "Probe protected routes with missing, stale, forged or alternate-path credentials against an anonymous baseline.",
        "secure": "Every protected route rejects unauthenticated/invalid sessions and enforces the verification step.",
        "vulnerable": "A protected resource or action succeeds without valid auth or with a bypassed verification step.",
        "validation": "The same protected resource is served without valid credentials while a negative control is rejected.",
    },
    "Mass assignment": {
        "weight": 88,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["POST", "PUT", "PATCH"],
        "budget": 6,
        "side_effects": ["modifies the caller's own profile/object only; use a test account and revert"],
        "why": "Binding caller JSON onto models can set privileged fields (role, is_admin, owner, price).",
        "hypothesis": "{endpoint} binds caller-supplied fields into a model without an allow-list.",
        "method_text": "Add privileged field names from the object schema/UI to a legitimate update on a test account and observe the stored value.",
        "secure": "Only declared fields are bound; privileged fields are ignored/rejected.",
        "vulnerable": "A privileged field (role/is_admin/owner/price) changes and is reflected in the response or a re-read.",
        "validation": "A re-read of the caller's own object shows the privileged field changed via the request.",
    },
    "Excessive data exposure": {
        "weight": 80,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["GET"],
        "budget": 4,
        "side_effects": ["read-only; never exfiltrate more than a minimal proof record"],
        "why": "APIs often return the full object including PII/secrets the UI hides.",
        "hypothesis": "{endpoint} returns object fields beyond those needed by the caller's role.",
        "method_text": "Compare the API response for the caller's own object against the UI; look for hidden PII, tokens, internal flags or other users' fields.",
        "secure": "Responses are shaped per role and omit sensitive fields.",
        "vulnerable": "Sensitive fields (PII, tokens, internal flags, other users) appear in the response.",
        "validation": "A redacted field that is clearly sensitive (never full PII dumps) is present in the captured response.",
    },
    "Business logic abuse": {
        "weight": 88,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["POST", "PUT"],
        "budget": 6,
        "side_effects": ["use a test account and reversible values; do not complete real payments or destructive states"],
        "why": "Workflow/state assumptions can be violated for free purchases, privilege gain or approval bypass.",
        "hypothesis": "{endpoint} trusts client-supplied workflow state, price, quantity or step ordering.",
        "method_text": "Replay a legitimate workflow while altering one trusted value or skipping one step on a test account; compare to the intended rule.",
        "secure": "Server recomputes/validates price, state and step order for every transition.",
        "vulnerable": "A manipulated value or skipped step reaches a state that should be impossible.",
        "validation": "The unintended state is reached on a test account with evidence and is reversible/restorable.",
    },
    "Race condition": {
        "weight": 82,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["POST"],
        "budget": 8,
        "side_effects": ["use a test account with a bounded number of concurrent requests; restore state"],
        "why": "(Non-)atomic check-then-act allows coupon reuse, double-spend, limit bypass or duplicate redemption.",
        "hypothesis": "{endpoint} performs a check-then-act operation without atomicity/locking.",
        "method_text": "Send a small bounded burst of concurrent identical requests for a one-time action on a test account and compare with the single-request result.",
        "secure": "Exactly one request succeeds; the rest are rejected idempotently.",
        "vulnerable": "More than one concurrent request succeeds for a once-only action.",
        "validation": "At least two successes are observed for an action intended to succeed once, with the extra state reverted.",
    },
    "OAuth / OIDC misconfiguration": {
        "weight": 86,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated"],
        "methods": ["GET", "POST"],
        "budget": 6,
        "side_effects": ["use your own test accounts; do not link or take over real accounts"],
        "why": "Weak redirect_uri/state/token validation enables account takeover or token theft.",
        "hypothesis": "{endpoint} accepts an unvalidated redirect_uri, missing state, or token leakage vector in the OAuth/OIDC flow.",
        "method_text": "Exercise the authorization/callback flow with altered redirect_uri, missing/replayed state and response-mode parameters using test accounts.",
        "secure": "redirect_uri is exact-match allow-listed, state is single-use, and tokens/codes are never leaked to untrusted origins.",
        "vulnerable": "A code/token is sent to an attacker-controlled redirect or the state check is bypassable.",
        "validation": "A code/token for the tester's own account is delivered to a non-allow-listed redirect, proven end to end.",
    },
    "GraphQL abuse": {
        "weight": 84,
        "endpoint_kind": "endpoint",
        "auth_roles": ["low_priv"],
        "methods": ["POST"],
        "budget": 6,
        "side_effects": ["read-only; bounded query complexity; no DoS/batching floods"],
        "why": "Introspection, aliasing and missing field-level authz expose data or bypass rate limits.",
        "hypothesis": "{endpoint} relies on client-side field filtering or lacks per-field authorization on GraphQL operations.",
        "method_text": "Inspect the schema (introspection/field suggestions) and request sensitive fields/mutations as a low-privilege account.",
        "secure": "Every field/mutation enforces authorization and query limits server-side.",
        "vulnerable": "A low-privilege caller reads or mutates privileged fields via GraphQL.",
        "validation": "A privileged field/mutation returns data or succeeds for a low-privilege caller with a baseline control.",
    },
    "HTTP request smuggling": {
        "weight": 78,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated"],
        "methods": ["POST"],
        "budget": 4,
        "side_effects": ["timing/behavior probe only; never poison shared queues or victim traffic"],
        "why": "Differential parsing of Content-Length/Transfer-Encoding can desync front-end and back-end.",
        "hypothesis": "{endpoint} sits behind proxy/backend pairs that disagree on request framing (CL.TE/TE.CL).",
        "method_text": "Use benign timing probes with ambiguous CL/TE framing; compare behavior across a direct vs proxied request without smuggling a victim request.",
        "secure": "Front-end and back-end normalize framing identically and reject ambiguous requests.",
        "vulnerable": "The backend processes a smuggled/extra request or responds out of order to a benign probe.",
        "validation": "A deterministic desync timing anomaly is reproduced with a benign probe and a negative control request.",
    },
    "Web cache poisoning / deception": {
        "weight": 76,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated"],
        "methods": ["GET"],
        "budget": 4,
        "side_effects": ["only cache keys you own/can bust; never poison shared production traffic"],
        "why": "Unkeyed headers/paths can store attacker content or sensitive authenticated responses.",
        "hypothesis": "{endpoint} caches responses keyed without a caller-controlled header or path component.",
        "method_text": "Send a harmless unique marker in candidate unkeyed headers/query order and check whether it is cached and served to a second identical request.",
        "secure": "Cache keys include all response-affecting inputs and authenticated responses are never shared.",
        "vulnerable": "The marker/authenticated content is served from cache to a different request/identity.",
        "validation": "A marker response is retrieved by a second request (or another session) and the cache entry can be busted.",
    },
    "Subdomain takeover": {
        "weight": 78,
        "endpoint_kind": "host",
        "auth_roles": ["unauthenticated"],
        "methods": ["GET"],
        "budget": 4,
        "side_effects": ["passive DNS/HTTP fingerprint only; do not claim the resource on a third-party service without operator approval"],
        "why": "Dangling DNS records pointing at unclaimed cloud/SaaS resources enable content control under the target domain.",
        "hypothesis": "{host} has a DNS record pointing to an unclaimed third-party resource (CNAME dangling).",
        "method_text": "Resolve the host and fingerprint the response/error for an unclaimed provider signature; verify without provisioning the resource.",
        "secure": "Every DNS record resolves to an actively owned resource.",
        "vulnerable": "The record points to an unclaimed provider error/landing that a third party could register.",
        "validation": "The provider-specific unclaimed-resource error is captured for the in-scope host and the CNAME target is confirmed.",
    },
    "Secrets exposure in client code": {
        "weight": 80,
        "endpoint_kind": "host",
        "auth_roles": ["unauthenticated"],
        "methods": ["GET"],
        "budget": 4,
        "side_effects": ["read-only; redact any secret found and report only metadata/location"],
        "why": "SPA bundles, source maps and public repos can leak API keys, tokens or internal endpoints.",
        "hypothesis": "{host} serves JavaScript/source maps or public config containing secrets or internal endpoints.",
        "method_text": "Fetch public JS bundles/source maps and public config; search for credential patterns and internal hosts; redact values before recording.",
        "secure": "No secrets or internal-only endpoints are shipped to clients/public sources.",
        "vulnerable": "A live secret key or internal credential is present in a public client artifact.",
        "validation": "The artifact location and a redacted snippet are captured; confirm the secret is real and active without using it beyond a benign check.",
    },
    "CRLF / header injection": {
        "weight": 70,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated"],
        "methods": ["GET"],
        "budget": 4,
        "side_effects": ["none; do not inject cacheable or victim-facing headers"],
        "why": "Unsanitized input in headers/redirects can inject response headers or split messages.",
        "hypothesis": "{endpoint} reflects {param} into a response header without stripping CR/LF.",
        "method_text": "Send benign encoded CR/LF sequences in {param} and inspect whether a new header is injected.",
        "secure": "CR/LF and control characters are rejected or stripped from header-bound input.",
        "vulnerable": "An injected header or split response is observed.",
        "validation": "A harmless injected header appears in the response with a negative control.",
    },
    "CORS misconfiguration": {
        "weight": 62,
        "endpoint_kind": "endpoint",
        "auth_roles": ["unauthenticated"],
        "methods": ["GET"],
        "budget": 4,
        "side_effects": ["none"],
        "why": "Reflecting arbitrary Origins with credentials lets a third-party site read authenticated responses.",
        "hypothesis": "{endpoint} reflects an arbitrary Origin with Access-Control-Allow-Credentials true.",
        "method_text": "Send an Origin: attacker-controlled header and inspect ACAO/ACAC; verify a credentialed cross-origin read is actually possible.",
        "secure": "Only allow-listed Origins are echoed and credentials are not combined with wildcard/reflection.",
        "vulnerable": "An arbitrary Origin is reflected with credentials enabled.",
        "validation": "The response reflects the test Origin with credentials, and sensitive data would be readable cross-origin.",
    },
}


def _norm(s: str) -> str:
    return " ".join(s.lower().split())


def _class_tokens(text: str) -> list[str]:
    return [t for t in re.split(r"[,;/]", text) if t.strip()]


def _eligibility(policy: ProgramPolicy, category: str) -> tuple[bool, bool, list[str]]:
    """Return (eligible, requires_approval, rule_refs) for a category.

    eligible=False means the category is explicitly prohibited and must be skipped.
    requires_approval=True means it is not explicitly permitted (silence → assume
    not permitted until an operator approves)."""
    if not policy.authorized:
        return False, False, ["program not authorized"]
    cat = _norm(category)
    prohibited_refs: list[str] = []
    eligible_refs: list[str] = []
    for r in policy.rules:
        if r.category == "prohibited_vulnerabilities":
            for tok in _class_tokens(r.text):
                tok = _norm(tok)
                if tok and (tok in cat or cat in tok):
                    prohibited_refs.append(r.source)
        elif r.category == "eligible_vulnerabilities":
            for tok in _class_tokens(r.text):
                tok = _norm(tok)
                if tok and (tok in cat or cat in tok):
                    eligible_refs.append(r.source)
    if prohibited_refs:
        return False, False, prohibited_refs
    if eligible_refs:
        return True, False, eligible_refs
    return True, True, []  # unknown → allowed only with approval


def _endpoints(assets: list[Asset], scope: Scope) -> list[str]:
    urls: list[str] = []
    for a in assets:
        if a.url:
            urls.append(a.url)
    for a in assets:
        if a.host and not a.url:
            urls.append(f"https://{a.host}/")
    if urls:
        return sorted(set(urls))
    # Fall back to the in-scope roots (no recon yet).
    return [p if p.startswith(("http://", "https://")) else f"https://{p}/" for p in scope.in_scope]


def _hosts(endpoints: list[str]) -> list[str]:
    from urllib.parse import urlsplit

    return sorted({urlsplit(u).netloc or urlsplit(u).hostname or u for u in endpoints})


def generate_strategy(
    policy: ProgramPolicy,
    scope: Scope,
    assets: list[Asset] | None = None,
    findings: list[Any] | None = None,
) -> list[TestSpec]:
    """Generate a prioritized, hypothesis-driven test plan for an authorized target."""
    assets = assets or []
    findings = findings or []
    endpoints = _endpoints(assets, scope)
    hosts = _hosts(endpoints)

    # Recon evidence: known endpoints/findings raise priority of matching tests.
    known_urls = {u for u in endpoints if u.startswith(("http://", "https://"))}
    known_categories = {_norm(f.category) for f in findings if getattr(f, "category", "")}

    tests: list[TestSpec] = []
    for category, spec in CATALOG.items():
        eligible, requires_approval, refs = _eligibility(policy, category)
        if not eligible:
            continue  # explicitly prohibited — never proposed

        targets: list[str]
        if spec["endpoint_kind"] == "host":
            targets = hosts or [urlsplit(e).netloc or e for e in endpoints]
        else:
            targets = endpoints

        for target in targets[:6]:
            param = _guess_param(category)
            role = spec["auth_roles"][0]
            evidence_bonus = 0
            if spec["endpoint_kind"] == "endpoint" and any(t in target for t in ("?", "login", "search", "api", "upload", "callback", "redirect", "url")):
                evidence_bonus += 10
            if known_categories and any(_norm(category).split()[0] in c or c in _norm(category) for c in known_categories):
                evidence_bonus += 10
            if requires_approval:
                evidence_bonus -= 20  # unknown policies rank lower pending review

            priority = max(0, min(100, spec["weight"] + evidence_bonus))

            tests.append(
                TestSpec(
                    id="vh-" + stable_id(category, target, length=8),
                    category=category,
                    endpoint=target,
                    why_interesting=spec["why"],
                    hypothesis=spec["hypothesis"].format(endpoint=target, host=target, param=param, role=role),
                    auth_role=role,
                    preconditions=_preconditions(policy, category),
                    method=spec["method_text"].format(endpoint=target, host=target, param=param, role=role),
                    secure_behavior=spec["secure"],
                    vulnerable_behavior=spec["vulnerable"],
                    allowed_methods=list(spec["methods"]),
                    request_budget=spec["budget"],
                    side_effects=list(spec["side_effects"]),
                    rule_refs=refs or ["not explicitly permitted — requires operator approval"],
                    requires_approval=requires_approval,
                    validation_criteria=spec["validation"],
                    priority=priority,
                )
            )

    tests.sort(key=lambda t: (-t.priority, t.category, t.endpoint))
    return tests


def _guess_param(category: str) -> str:
    guesses = {
        "SQL injection": "a query/filter parameter (e.g. q or email)",
        "NoSQL injection": "the credential/filter field",
        "Cross-site scripting (XSS)": "a reflected input field (e.g. q)",
        "Server-side request forgery (SSRF)": "the URL field",
        "XML external entity (XXE)": "the uploaded file",
        "IDOR / broken object-level authorization": "the object id",
        "Broken access control": "the privileged route/field",
        "Path traversal / LFI": "the file/path parameter",
        "File upload": "the upload field",
        "Open redirect": "the redirect target parameter",
        "JWT weaknesses": "the Authorization token",
        "Command injection": "a command/input parameter",
        "SSTI": "the template input",
        "Deserialization": "the serialized body",
        "Prototype pollution": "the JSON body",
        "CSRF": "the state-changing request",
        "Information disclosure": "error/static paths",
        "Security misconfiguration / headers": "response headers",
        "Authentication bypass": "the protected route/session/MFA check",
        "Mass assignment": "the JSON body object fields",
        "Excessive data exposure": "the response object fields",
        "Business logic abuse": "the workflow/price/state field",
        "Race condition": "the one-time action endpoint",
        "OAuth / OIDC misconfiguration": "redirect_uri/state response parameters",
        "GraphQL abuse": "the GraphQL query/mutation fields",
        "HTTP request smuggling": "the request framing headers",
        "Web cache poisoning / deception": "unkeyed headers/path/query inputs",
        "Subdomain takeover": "the host's DNS CNAME target",
        "Secrets exposure in client code": "public JS bundles/source maps/config",
        "CRLF / header injection": "a header-bound input parameter",
        "CORS misconfiguration": "the Origin request header",
    }
    return guesses.get(category, "the input parameter")


def _preconditions(policy: ProgramPolicy, category: str) -> list[str]:
    pre: list[str] = []
    if not policy.authorized:
        pre.append("operator must authorize the program before any request")
    else:
        pre.append(f"program '{policy.program}' is authorized")
    pre.append(f"requests routed through the guarded engine only (no raw curl)")
    return pre


def write_test_plan(graph, tests: list[TestSpec]) -> None:
    """Persist the plan into the ARTEX graph under the 'test_plan' key."""
    def apply(g: dict[str, Any]) -> dict[str, Any]:
        g["test_plan"] = [t.to_dict() for t in tests]
        return g

    graph.mutate(apply)


def read_test_plan(graph) -> list[dict[str, Any]]:
    return graph.load().get("test_plan", [])


def render_strategy(tests: list[TestSpec]) -> str:
    lines = ["# Bug Bounty Testing Strategy", ""]
    if not tests:
        lines.append("No tests generated (program not authorized or all classes prohibited).")
        return "\n".join(lines)
    for t in tests:
        mark = "🔒 approval required" if t.requires_approval else "✅ authorized"
        lines.append(f"## [{t.priority}] {t.category} — {t.endpoint}")
        lines.append(f"- **Hypothesis:** {t.hypothesis}")
        lines.append(f"- **Why:** {t.why_interesting}")
        lines.append(f"- **Auth role:** {t.auth_role} · **Approval:** {mark}")
        lines.append(f"- **Method:** {t.method}")
        lines.append(f"- **Secure behavior:** {t.secure_behavior}")
        lines.append(f"- **Vulnerable behavior:** {t.vulnerable_behavior}")
        lines.append(f"- **Allowed methods:** {', '.join(t.allowed_methods)} · **budget:** {t.request_budget} req")
        lines.append(f"- **Side effects:** {'; '.join(t.side_effects)}")
        lines.append(f"- **Program rules:** {', '.join(t.rule_refs) or '—'}")
        lines.append(f"- **Validate:** {t.validation_criteria}")
        lines.append("")
    return "\n".join(lines)
