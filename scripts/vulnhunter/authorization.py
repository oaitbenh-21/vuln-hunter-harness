"""Central deterministic execution authorization.

This module is the single policy boundary consulted before outbound requests. It
combines program authorization (with revocation and expiry), scope, execution
profile, optional vulnerability-policy eligibility, explicit state-change consent
and task deadlines. Every denial carries a stable machine-readable reason code.

LLM agents are never trusted to perform these checks themselves.
"""

from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

from .policy import ProgramPolicy, class_eligibility
from .scope import Scope, ScopeDecision
from .utils import normalize_host


PROFILES = ("passive", "active_safe", "controlled_proof")
DEFAULT_PROFILE = "active_safe"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
PROFILE_METHODS: dict[str, frozenset[str]] = {
    "passive": SAFE_METHODS,
    "active_safe": SAFE_METHODS,
    "controlled_proof": SAFE_METHODS | STATE_CHANGING_METHODS,
}

# Stable reason codes. Callers may branch on these without parsing prose.
OK = "ok"
INVALID_TARGET = "invalid_target"
INVALID_CONFIGURATION = "invalid_configuration"
NOT_AUTHORIZED = "not_authorized"
AUTHORIZATION_REVOKED = "authorization_revoked"
AUTHORIZATION_EXPIRED = "authorization_expired"
OUT_OF_SCOPE = "out_of_scope"
DENIED_HOST = "denied_host"
PRIVATE_TARGET_REQUIRES_LAB = "private_target_requires_lab"
PROFILE_UNKNOWN = "profile_unknown"
METHOD_UNKNOWN = "method_unknown"
METHOD_NOT_ALLOWED_BY_PROFILE = "method_not_allowed_by_profile"
STATE_CHANGING_REQUIRES_CONTROLLED_PROOF = "state_changing_requires_controlled_proof"
STATE_CHANGING_NOT_APPROVED = "state_changing_not_approved"
POLICY_DENIED = "policy_denied"
POLICY_APPROVAL_REQUIRED = "policy_approval_required"
DEADLINE_EXCEEDED = "deadline_exceeded"


@dataclass
class AuthorizationRequest:
    target: str
    method: str = "GET"
    allow_state_changing: bool = False
    vuln_class: str = ""
    approval: bool = False
    task_id: str = ""
    agent: str = ""


@dataclass
class AuthorizationDecision:
    allowed: bool
    reason_code: str
    reason: str
    profile: str
    host: str = ""
    matched_pattern: str = ""
    target: str = ""
    method: str = "GET"
    scope: dict[str, Any] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return self.allowed

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def normalize_profile(profile: str | None) -> str | None:
    raw = (profile or "").strip().lower().replace("-", "_")
    if not raw:
        return DEFAULT_PROFILE
    return raw if raw in PROFILES else None


def _deny(
    code: str,
    reason: str,
    *,
    profile: str,
    target: str = "",
    method: str = "GET",
    host: str = "",
    matched_pattern: str = "",
    scope: dict[str, Any] | None = None,
) -> AuthorizationDecision:
    return AuthorizationDecision(
        allowed=False,
        reason_code=code,
        reason=reason,
        profile=profile,
        host=host,
        matched_pattern=matched_pattern,
        target=target,
        method=method,
        scope=scope or {},
    )


class AuthorizationService:
    """Authorize each outbound execution against current scope and profile state.

    ``scope_loader`` is optional. When supplied, it is called before every
    decision so revoking authorization or tightening scope takes effect
    immediately, even in a long-running process or concurrent worker pool.
    """

    def __init__(
        self,
        scope: Scope,
        *,
        profile: str | None = None,
        scope_loader: Callable[[], Scope] | None = None,
        policy: ProgramPolicy | None = None,
        clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.scope = scope
        self.profile = profile
        self.scope_loader = scope_loader
        self.policy = policy
        self._clock = clock
        self._monotonic = monotonic
        self._lock = threading.RLock()

    def _effective_profile(self, scope: Scope) -> tuple[str | None, str]:
        requested = self.profile if self.profile not in (None, "") else scope.execution_profile
        normalized = normalize_profile(requested)
        return normalized, str(requested or "")

    def _current_scope(self) -> tuple[Scope | None, str]:
        with self._lock:
            scope = self.scope
            if self.scope_loader is not None:
                try:
                    loaded = self.scope_loader()
                except Exception as exc:  # noqa: BLE001 - fail closed on reload errors
                    return None, f"scope reload failed: {exc}"
                if not isinstance(loaded, Scope):
                    return None, "scope reload returned no Scope"
                scope = loaded
                self.scope = scope
            return scope, ""

    def authorize(
        self,
        target: str | AuthorizationRequest,
        *,
        method: str = "GET",
        allow_state_changing: bool = False,
        vuln_class: str = "",
        approval: bool = False,
        task_id: str = "",
        agent: str = "",
        deadline_monotonic: float | None = None,
    ) -> AuthorizationDecision:
        if isinstance(target, AuthorizationRequest):
            request = target
        else:
            request = AuthorizationRequest(
                target=target,
                method=method,
                allow_state_changing=allow_state_changing,
                vuln_class=vuln_class,
                approval=approval,
                task_id=task_id,
                agent=agent,
            )
        method_name = (request.method or "").strip().upper()
        target_str = request.target if isinstance(request.target, str) else ""
        scope, reload_error = self._current_scope()
        if scope is None:
            return _deny(
                INVALID_CONFIGURATION,
                reload_error,
                profile=str(self.profile or ""),
                target=target_str,
                method=method_name,
            )
        profile, requested_profile = self._effective_profile(scope)
        if profile is None:
            return _deny(
                PROFILE_UNKNOWN,
                f"unknown execution profile '{requested_profile}' (expected one of {', '.join(PROFILES)})",
                profile=requested_profile,
                target=target_str,
                method=method_name,
            )
        if method_name not in SAFE_METHODS | STATE_CHANGING_METHODS:
            return _deny(
                METHOD_UNKNOWN,
                f"HTTP method '{method_name or '(empty)'}' is not supported",
                profile=profile,
                target=target_str,
                method=method_name,
            )
        if deadline_monotonic is not None and self._monotonic() >= deadline_monotonic:
            return _deny(
                DEADLINE_EXCEEDED,
                "task deadline has been exceeded",
                profile=profile,
                target=target_str,
                method=method_name,
            )

        from datetime import datetime, timezone

        current_dt = datetime.fromtimestamp(self._clock(), tz=timezone.utc)
        scope_decision = scope.check(target_str, now=current_dt)
        scope_dict = scope_decision.to_dict()
        if not scope_decision.allowed:
            code = scope_decision.reason_code or OUT_OF_SCOPE
            # Preserve specific authorization lifecycle codes; all scope failures
            # are represented explicitly and remain fail-closed.
            if code not in {
                NOT_AUTHORIZED,
                AUTHORIZATION_REVOKED,
                AUTHORIZATION_EXPIRED,
                INVALID_CONFIGURATION,
                INVALID_TARGET,
                OUT_OF_SCOPE,
                DENIED_HOST,
                PRIVATE_TARGET_REQUIRES_LAB,
            }:
                code = OUT_OF_SCOPE
            return _deny(
                code,
                scope_decision.reason,
                profile=profile,
                target=target_str,
                method=method_name,
                host=scope_decision.host,
                matched_pattern=scope_decision.matched_pattern,
                scope=scope_dict,
            )

        if self.policy is not None:
            if not self.policy.authorized:
                return _deny(
                    POLICY_DENIED,
                    "program policy is not authorized",
                    profile=profile,
                    target=target_str,
                    method=method_name,
                    host=scope_decision.host,
                    scope=scope_dict,
                )
            if request.vuln_class:
                eligible, requires_approval, refs = class_eligibility(self.policy, request.vuln_class)
                if not eligible:
                    return _deny(
                        POLICY_DENIED,
                        f"vulnerability class '{request.vuln_class}' is prohibited"
                        + (f" ({', '.join(refs)})" if refs else ""),
                        profile=profile,
                        target=target_str,
                        method=method_name,
                        host=scope_decision.host,
                        scope=scope_dict,
                    )
                if requires_approval and not request.approval:
                    return _deny(
                        POLICY_APPROVAL_REQUIRED,
                        f"vulnerability class '{request.vuln_class}' requires explicit operator approval",
                        profile=profile,
                        target=target_str,
                        method=method_name,
                        host=scope_decision.host,
                        scope=scope_dict,
                    )

        if method_name not in PROFILE_METHODS[profile]:
            if method_name in STATE_CHANGING_METHODS:
                return _deny(
                    STATE_CHANGING_REQUIRES_CONTROLLED_PROOF,
                    f"state-changing method {method_name} requires the controlled_proof profile",
                    profile=profile,
                    target=target_str,
                    method=method_name,
                    host=scope_decision.host,
                    scope=scope_dict,
                )
            return _deny(
                METHOD_NOT_ALLOWED_BY_PROFILE,
                f"method {method_name} is not permitted by profile '{profile}'",
                profile=profile,
                target=target_str,
                method=method_name,
                host=scope_decision.host,
                scope=scope_dict,
            )
        if method_name in STATE_CHANGING_METHODS and not request.allow_state_changing:
            return _deny(
                STATE_CHANGING_NOT_APPROVED,
                f"state-changing method {method_name} requires explicit per-request approval",
                profile=profile,
                target=target_str,
                method=method_name,
                host=scope_decision.host,
                scope=scope_dict,
            )

        return AuthorizationDecision(
            allowed=True,
            reason_code=OK,
            reason=scope_decision.reason,
            profile=profile,
            host=scope_decision.host,
            matched_pattern=scope_decision.matched_pattern,
            target=target_str,
            method=method_name,
            scope=scope_dict,
        )


__all__ = [
    "AuthorizationDecision",
    "AuthorizationRequest",
    "AuthorizationService",
    "DEFAULT_PROFILE",
    "PROFILES",
    "PROFILE_METHODS",
    "SAFE_METHODS",
    "STATE_CHANGING_METHODS",
    "normalize_profile",
]
