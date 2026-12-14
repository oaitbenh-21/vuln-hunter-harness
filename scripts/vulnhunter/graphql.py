"""GraphQL endpoint discovery, bounded introspection and authorization review."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urljoin, urlsplit

from .config import Workspace
from .http_client import HttpClient
from .models import Evidence, Finding
from .storage import Store
from .utils import ensure_dir, url_host, write_text


INTROSPECTION_QUERY = """
query VHIntrospection {
  __schema {
    queryType { name }
    mutationType { name }
    subscriptionType { name }
    types {
      name
      kind
      fields {
        name
        args { name type { name kind ofType { name kind } } }
        type { name kind ofType { name kind } }
      }
    }
  }
}
""".strip()


SENSITIVE_MUTATION_MARKERS = (
    "delete", "remove", "update", "create", "admin", "role", "permission",
    "password", "email", "transfer", "payment", "invite", "export", "impersonate",
)


def _post_graphql(client: HttpClient, endpoint: str, query: str, variables: dict | None = None) -> Any:
    body = json.dumps({"query": query, "variables": variables or {}})
    resp = client.request(
        "POST",
        endpoint,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        body=body,
        allow_state_changing=True,
    )
    return resp


def discover_endpoint(client: HttpClient, base_url: str, candidates: list[str]) -> str:
    if "://" not in base_url:
        base_url = "https://" + base_url
    for path in candidates:
        url = urljoin(base_url.rstrip("/") + "/", path.lstrip("/"))
        if not client.scope.check(url).allowed:
            continue
        resp = _post_graphql(client, url, "{__typename}")
        data = resp.json()
        if resp.status == 200 and isinstance(data, dict) and ("data" in data or "errors" in data):
            if isinstance(data.get("data"), dict):
                return url
    return ""


def introspect(client: HttpClient, endpoint: str, max_types: int = 400) -> dict[str, Any]:
    resp = _post_graphql(client, endpoint, INTROSPECTION_QUERY)
    data = resp.json() or {}
    schema = (data.get("data") or {}).get("__schema") if isinstance(data, dict) else None
    enabled = bool(schema and schema.get("types"))
    result: dict[str, Any] = {
        "endpoint": endpoint,
        "status": resp.status,
        "introspection_enabled": enabled,
        "errors": data.get("errors") if isinstance(data, dict) else None,
        "query_type": (schema or {}).get("queryType", {}).get("name") if schema else None,
        "mutation_type": (schema or {}).get("mutationType", {}).get("name") if schema else None,
        "types": {},
    }
    if not enabled:
        return result

    types: dict[str, Any] = {}
    for t in schema.get("types", [])[:max_types]:
        name = t.get("name") or ""
        if name.startswith("__"):
            continue
        fields = []
        for f in t.get("fields") or []:
            args = [
                {
                    "name": a.get("name"),
                    "type": _type_name(a.get("type") or {}),
                }
                for a in (f.get("args") or [])
            ]
            fields.append({"name": f.get("name"), "type": _type_name(f.get("type") or {}), "args": args})
        types[name] = {"kind": t.get("kind"), "fields": fields}
    result["types"] = types
    return result


def _type_name(t: dict[str, Any]) -> str:
    if t.get("name"):
        return str(t["name"])
    inner = _type_name(t.get("ofType") or {})
    kind = t.get("kind")
    if kind == "NON_NULL":
        return inner + "!"
    if kind == "LIST":
        return "[" + inner + "]"
    return inner or "?"


def findings_from_schema(schema: dict[str, Any], *, auth_observed: bool = False) -> list[Finding]:
    out: list[Finding] = []
    endpoint = schema.get("endpoint", "")
    host = url_host(endpoint)
    if schema.get("introspection_enabled"):
        out.append(
            Finding(
                title="GraphQL introspection is enabled",
                category="graphql",
                severity="low",
                confidence=0.9,
                status="needs_review",
                asset=host,
                endpoint=endpoint,
                method="POST",
                description=(
                    "The GraphQL endpoint answers full introspection queries. This exposes the schema, "
                    "including types, fields and arguments, to any client."
                ),
                impact=(
                    "Introspection accelerates discovery of hidden fields and mutations. On its own it is "
                    "informational; it becomes significant when combined with weak field-level authorization."
                ),
                remediation=(
                    "Disable introspection in production or restrict it to trusted clients. Enforce "
                    "authorization at the field and resolver level regardless."
                ),
                agent="graphql_hunter",
                tags=["graphql", "introspection", "info-disclosure"],
                evidence=[Evidence(kind="schema", title="Introspection response", notes=json.dumps(schema.get("types", {}))[:4000])],
            )
        )

    mutation_type = schema.get("mutation_type")
    sensitive_mutations: list[str] = []
    if mutation_type and mutation_type in schema.get("types", {}):
        for f in schema["types"][mutation_type].get("fields", []):
            name = (f.get("name") or "").lower()
            if any(m in name for m in SENSITIVE_MUTATION_MARKERS):
                sensitive_mutations.append(f.get("name") or "")
    if sensitive_mutations:
        out.append(
            Finding(
                title="Sensitive GraphQL mutations exposed",
                category="graphql",
                severity="low",
                confidence=0.45,
                status="needs_review",
                asset=host,
                endpoint=endpoint,
                method="POST",
                description=(
                    "Introspection lists sensitive mutations: " + ", ".join(sensitive_mutations[:25]) + ". "
                    "Whether they are improperly authorized requires authenticated testing."
                ),
                impact="If a mutation lacks object/function-level authorization, an authenticated user could modify data they do not own.",
                preconditions="The program permits authenticated testing with provided test accounts.",
                remediation="Enforce per-object and per-role authorization in resolvers; add automated authorization tests.",
                agent="graphql_hunter",
                tags=["graphql", "authorization", "bola"],
                evidence=[Evidence(kind="schema", title="Sensitive mutations", notes="\n".join(sensitive_mutations))],
            )
        )
    return out


def analyze_and_store(
    ws: Workspace,
    store: Store,
    client: HttpClient,
    *,
    base_url: str,
    endpoint: str = "",
    candidates: list[str] | None = None,
) -> dict[str, Any]:
    ensure_dir(ws.processed_dir)
    endpoint = endpoint or discover_endpoint(client, base_url, candidates or ["/graphql"])
    if not endpoint:
        result = {"base_url": base_url, "endpoint": "", "introspection_enabled": False, "discovered": False}
        store.mark_module("graphql", "done", endpoint="", discovered=False)
        return result
    schema = introspect(client, endpoint)
    schema["base_url"] = base_url
    host = url_host(endpoint)
    write_text(ws.processed_dir / f"graphql-schema-{host}.json", json.dumps(schema, indent=2))
    store.write_json(f"endpoints/graphql-{host}.json", schema)
    findings = findings_from_schema(schema)
    if findings:
        store.add_findings(findings)
    store.mark_module("graphql", "done", endpoint=endpoint, introspection=schema.get("introspection_enabled"))
    return schema
