"""OpenAPI/Swagger discovery and authorization/exposure review."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urljoin, urlsplit

from .config import Workspace
from .http_client import HttpClient
from .models import Evidence, Finding
from .storage import Store
from .utils import ensure_dir, url_host, write_text


BOLA_PARAMS = {
    "id", "uuid", "guid", "user_id", "userid", "account_id", "accountid", "order_id",
    "orderid", "invoice_id", "customer_id", "tenant_id", "org_id", "project_id",
    "file_id", "document_id", "member_id", "team_id", "owner", "email",
}

MASS_ASSIGN_FIELDS = {
    "role", "roles", "is_admin", "isadmin", "admin", "permissions", "permission",
    "account_type", "accounttype", "balance", "credits", "owner", "owner_id",
    "verified", "email_verified", "plan", "subscription", "tenant_id", "org_id",
    "password", "password_hash", "api_key", "status", "approved",
}

METHODS = ("get", "post", "put", "patch", "delete", "head", "options")


def fetch_spec(client: HttpClient, base_url: str, paths: list[str]) -> tuple[str, dict[str, Any], str]:
    if "://" not in base_url:
        base_url = "https://" + base_url
    for path in paths:
        url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
        if not client.scope.check(url).allowed:
            continue
        resp = client.get(url)
        if resp.status != 200 or not resp.body:
            continue
        parsed = _parse_spec(resp.text)
        if parsed and (parsed.get("openapi") or parsed.get("swagger")):
            return url, parsed, ""
    return "", {}, "no public OpenAPI/Swagger document found"


def _parse_spec(text: str) -> dict[str, Any] | None:
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, ValueError):
        pass
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001
        return None


def analyze_spec(spec: dict[str, Any], spec_url: str) -> list[Finding]:
    out: list[Finding] = []
    host = url_host(spec_url)
    base_path = spec_url.rsplit("/", 1)[0]
    operations = _operations(spec)
    security_schemes = (spec.get("components") or {}).get("securitySchemes") or spec.get("securityDefinitions") or {}
    global_security = spec.get("security")

    unauthenticated: list[str] = []
    bola_ops: list[str] = []
    mass_assign_ops: list[str] = []

    for op in operations:
        path = op["path"]
        method = op["method"]
        op_id = f"{method.upper()} {path}"
        sec = op.get("security", global_security)
        if sec == [] or sec is None:
            unauthenticated.append(op_id)
        params = op.get("parameters") or []
        names = {str(p.get("name", "")).lower() for p in params if isinstance(p, dict)}
        if any(p in BOLA_PARAMS for p in names) or any(
            seg.replace("-", "_") in BOLA_PARAMS for seg in path.strip("/").split("/")
        ):
            bola_ops.append(op_id)
        body_fields = _body_property_names(op)
        if body_fields & MASS_ASSIGN_FIELDS:
            mass_assign_ops.append(op_id)

    if security_schemes:
        weak = [
            name
            for name, s in security_schemes.items()
            if isinstance(s, dict) and s.get("type") in ("http", "apiKey") and s.get("bearerFormat") is None
        ]
    else:
        weak = []

    if unauthenticated:
        out.append(
            Finding(
                title="OpenAPI operations documented without a security requirement",
                category="api",
                severity="medium",
                confidence=0.5,
                status="needs_review",
                asset=host,
                endpoint=spec_url,
                method="GET",
                description=(
                    f"{len(unauthenticated)} documented operation(s) declare no security requirement: "
                    + ", ".join(unauthenticated[:30])
                ),
                impact=(
                    "Some operations may be intentionally public. Others may be missing authentication. "
                    "Each listed operation must be verified with an unauthenticated request before reporting."
                ),
                remediation="Apply security at the server, not only in the specification; mark public operations explicitly.",
                agent="api_hunter",
                tags=["api", "auth", "openapi"],
                evidence=[Evidence(kind="schema", title="Unauthenticated operations", notes="\n".join(unauthenticated[:100]))],
            )
        )

    if bola_ops:
        out.append(
            Finding(
                title="API operations accept object identifiers (BOLA review required)",
                category="api",
                severity="low",
                confidence=0.35,
                status="needs_review",
                asset=host,
                endpoint=spec_url,
                method="GET",
                description=(
                    "The specification documents operations that take object identifiers, which are common "
                    "IDOR/BOLA surfaces: " + ", ".join(bola_ops[:30])
                ),
                impact=(
                    "If object-level authorization is missing, an authenticated user could read or modify other "
                    "users' objects by changing the identifier."
                ),
                preconditions="Two authenticated test identities supplied by the program are required to confirm.",
                remediation="Enforce object ownership on every request; never trust client-supplied identifiers alone.",
                agent="api_hunter",
                tags=["api", "bola", "idor", "openapi"],
                evidence=[Evidence(kind="schema", title="Object-identifier operations", notes="\n".join(bola_ops[:100]))],
            )
        )

    if mass_assign_ops:
        out.append(
            Finding(
                title="API request bodies include security-sensitive fields (mass assignment review)",
                category="api",
                severity="low",
                confidence=0.4,
                status="needs_review",
                asset=host,
                endpoint=spec_url,
                method="GET",
                description=(
                    "Request schemas contain privileged fields that may be mass-assignable: "
                    + ", ".join(mass_assign_ops[:30])
                ),
                impact="If the server binds request fields directly to models, a user could set privileged attributes.",
                preconditions="Requires an authenticated account and a safe test object.",
                remediation="Use explicit allow-lists (DTOs) for writable fields; never bind role/admin flags from client input.",
                agent="api_hunter",
                tags=["api", "mass-assignment", "openapi"],
                evidence=[Evidence(kind="schema", title="Mass-assignment candidates", notes="\n".join(mass_assign_ops[:100]))],
            )
        )

    out.append(
        Finding(
            title="Publicly accessible API specification",
            category="api",
            severity="informational",
            confidence=0.9,
            status="informational",
            asset=host,
            endpoint=spec_url,
            method="GET",
            description=(
                f"An OpenAPI/Swagger document is publicly accessible at {spec_url} "
                f"({len(operations)} operations documented)."
            ),
            impact="Documentation aids attackers in mapping the API; impact depends on what it reveals.",
            remediation="Restrict API docs to authenticated or internal users in production.",
            agent="api_hunter",
            tags=["api", "openapi", "info-disclosure"],
            evidence=[Evidence(kind="schema", title="Specification location", notes=spec_url)],
        )
    )
    return out


def _operations(spec: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for path, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method in METHODS:
            op = item.get(method)
            if isinstance(op, dict):
                merged = dict(op)
                merged["path"] = path
                merged["method"] = method
                out.append(merged)
    return out


def _body_property_names(op: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    body = op.get("requestBody")
    if isinstance(body, dict):
        for media in (body.get("content") or {}).values():
            schema = media.get("schema") if isinstance(media, dict) else None
            names |= _schema_props(schema or {})
    # Swagger 2.0
    for p in op.get("parameters") or []:
        if isinstance(p, dict) and p.get("in") == "body":
            names |= _schema_props(p.get("schema") or {})
    return names


def _schema_props(schema: dict[str, Any]) -> set[str]:
    names: set[str] = set()
    if not isinstance(schema, dict):
        return names
    for k in (schema.get("properties") or {}):
        names.add(str(k).lower())
    for key in ("allOf", "anyOf", "oneOf"):
        for sub in schema.get(key) or []:
            names |= _schema_props(sub)
    if schema.get("type") == "array":
        names |= _schema_props(schema.get("items") or {})
    return names


def run(
    ws: Workspace,
    store: Store,
    client: HttpClient,
    *,
    base_url: str,
    spec_paths: list[str] | None = None,
) -> dict[str, Any]:
    ensure_dir(ws.processed_dir)
    spec_url, spec, error = fetch_spec(client, base_url, spec_paths or [])
    if not spec:
        result = {"base_url": base_url, "found": False, "error": error}
        store.write_json("endpoints/openapi.json", result)
        store.mark_module("api", "done", found=False)
        return result

    host = url_host(spec_url)
    write_text(ws.processed_dir / f"openapi-{host}.json", json.dumps(spec, indent=2))
    operations = _operations(spec)
    result = {
        "base_url": base_url,
        "found": True,
        "spec_url": spec_url,
        "title": (spec.get("info") or {}).get("title", ""),
        "version": spec.get("openapi") or spec.get("swagger", ""),
        "operations": [
            {"path": o["path"], "method": o["method"].upper(), "summary": (o.get("summary") or "")[:120]}
            for o in operations
        ],
    }
    store.write_json("endpoints/openapi.json", result)
    findings = analyze_spec(spec, spec_url)
    if findings:
        store.add_findings(findings)
    store.mark_module("api", "done", found=True, operations=len(operations))
    return result
