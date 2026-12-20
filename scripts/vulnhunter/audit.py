"""Append-only audit log of every outbound request attempt."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .utils import ensure_dir, utc_now


class AuditLog:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        ensure_dir(self.path.parent)
        self._lock = threading.Lock()

    def record(self, event: dict[str, Any]) -> None:
        event = {"ts": utc_now(), **event}
        line = json.dumps(event, ensure_ascii=False, sort_keys=True)
        with self._lock:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")

    def request(
        self,
        method: str,
        url: str,
        *,
        allowed: bool,
        reason: str = "",
        status: int | None = None,
        bytes_seen: int = 0,
        error: str = "",
        host: str = "",
        reason_code: str = "",
        profile: str = "",
    ) -> None:
        self.record(
            {
                "type": "request",
                "method": method.upper(),
                "url": url,
                "host": host,
                "allowed": allowed,
                "reason": reason,
                "reason_code": reason_code,
                "profile": profile,
                "status": status,
                "bytes": bytes_seen,
                "error": error,
            }
        )

    def event(self, kind: str, **fields: Any) -> None:
        self.record({"type": kind, **fields})

    def tail(self, limit: int = 50) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        lines = self.path.read_text(encoding="utf-8", errors="replace").splitlines()
        out: list[dict[str, Any]] = []
        for line in lines[-limit:]:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out
