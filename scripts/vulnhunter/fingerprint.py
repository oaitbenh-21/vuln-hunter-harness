"""Technology and response fingerprinting from headers, cookies and body markers."""

from __future__ import annotations

import re
from typing import Any, Iterable

from .http_client import Response
from .utils import html_title


HEADER_TECH = {
    "server": "server",
    "x-powered-by": "powered-by",
    "x-generator": "generator",
    "x-drupal-cache": "Drupal",
    "x-aspnet-version": "ASP.NET",
    "x-aspnetmvc-version": "ASP.NET MVC",
    "x-runtime": "Ruby",
    "x-rack-cache": "Ruby/Rack",
    "cf-ray": "Cloudflare",
    "x-vercel-id": "Vercel",
    "x-amz-cf-id": "AWS CloudFront",
    "x-azure-ref": "Azure",
    "x-github-request-id": "GitHub",
}

COOKIE_TECH = {
    "phpsessid": "PHP",
    "jsessionid": "Java",
    "asp.net_sessionid": "ASP.NET",
    "aspsessionid": "Classic ASP",
    "laravel_session": "Laravel",
    "ci_session": "CodeIgniter",
    "django": "Django",
    "csrftoken": "Django",
    "wordpress": "WordPress",
    "wp-settings": "WordPress",
    "express": "Express",
    "connect.sid": "Express",
    "rails": "Ruby on Rails",
    "_rails_session": "Ruby on Rails",
}

BODY_TECH = {
    "wp-content": "WordPress",
    "wp-includes": "WordPress",
    "drupal": "Drupal",
    "cdn.shopify.com": "Shopify",
    "__next_data__": "Next.js",
    "_next/static": "Next.js",
    "ng-version": "Angular",
    "data-reactroot": "React",
    "__nuxt": "Nuxt",
    "vue.js": "Vue.js",
    "csrfmiddlewaretoken": "Django",
    "rails-ujs": "Ruby on Rails",
    "laravel": "Laravel",
    "swagger-ui": "Swagger UI",
    "graphiql": "GraphiQL",
}


def fingerprint(resp: Response) -> dict[str, Any]:
    tech: set[str] = set()
    headers = {k.lower(): v for k, v in resp.headers.items()}

    for header, label in HEADER_TECH.items():
        value = headers.get(header)
        if not value:
            continue
        if label in ("server", "powered-by", "generator"):
            tech.add(value.split(",")[0].strip())
        elif label in value or header in ("x-drupal-cache", "cf-ray", "x-vercel-id", "x-amz-cf-id", "x-azure-ref"):
            tech.add(label if label not in ("server",) else value)
        else:
            tech.add(label)

    cookie_header = headers.get("set-cookie", "") + " " + headers.get("cookie", "")
    low_cookie = cookie_header.lower()
    for marker, label in COOKIE_TECH.items():
        if marker in low_cookie:
            tech.add(label)

    body = resp.text
    low_body = body[:400000].lower()
    for marker, label in BODY_TECH.items():
        if marker in low_body:
            tech.add(label)

    if re.search(r'content-security-policy', low_body):
        pass
    if re.search(r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)', body, re.I):
        m = re.search(r'<meta[^>]+name=["\']generator["\'][^>]+content=["\']([^"\']+)', body, re.I)
        if m:
            tech.add(m.group(1)[:80])

    return {
        "url": resp.url,
        "status": resp.status,
        "title": html_title(body),
        "server": headers.get("server", ""),
        "powered_by": headers.get("x-powered-by", ""),
        "tech": sorted(t for t in tech if t),
        "content_type": headers.get("content-type", ""),
        "content_length": headers.get("content-length", ""),
        "cdn": _detect_cdn(headers),
        "waf": _detect_waf(headers, body),
    }


def _detect_cdn(headers: dict[str, str]) -> str:
    if "cf-ray" in headers:
        return "Cloudflare"
    if "x-amz-cf-id" in headers:
        return "CloudFront"
    if "x-vercel-id" in headers:
        return "Vercel"
    if "x-fastly-request-id" in headers:
        return "Fastly"
    if "x-azure-ref" in headers:
        return "Azure"
    return ""


def _detect_waf(headers: dict[str, str], body: str) -> str:
    server = headers.get("server", "").lower()
    if "cloudflare" in server or "cf-ray" in headers:
        return "Cloudflare"
    if "akamai" in server or "akamai" in body[:5000].lower():
        return "Akamai"
    if "incap_ses" in headers.get("set-cookie", "").lower():
        return "Imperva"
    if "x-sucuri-id" in headers:
        return "Sucuri"
    if "awselb" in headers.get("set-cookie", "").lower():
        return "AWS ELB"
    return ""


def merge_fingerprints(existing: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    out = dict(existing)
    for key, value in new.items():
        if key == "tech":
            out["tech"] = sorted(set(out.get("tech", [])) | set(value or []))
        else:
            out[key] = value
    return out


def tech_summary(fingerprints: Iterable[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for fp in fingerprints:
        for tech in fp.get("tech", []):
            counts[tech] = counts.get(tech, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
