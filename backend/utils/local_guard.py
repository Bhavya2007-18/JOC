"""Restrict the API to the local machine and to JOC's own UI.

JOC can kill processes and delete files, so a web page the user happens to visit
must never be able to reach it. CORS headers alone are not enough: "simple"
cross-site requests and WebSockets are sent regardless, and DNS rebinding can
make a hostile site look same-origin. Every request is therefore checked for:

* a loopback client address (stops other machines on the network),
* a loopback ``Host`` header (stops DNS rebinding),
* an ``Origin`` that is JOC itself or the local dev server (stops other sites).

Set ``JOC_ALLOWED_HOSTS`` (comma separated host names) to deliberately expose
the API to other machines.
"""

from __future__ import annotations

import ipaddress
import os
from typing import Iterable, Optional, Set
from urllib.parse import urlsplit

from starlette.responses import JSONResponse

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


def allowed_hosts_from_env() -> Set[str]:
    raw = os.getenv("JOC_ALLOWED_HOSTS", "")
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def _hostname(netloc: str) -> Optional[str]:
    try:
        return urlsplit(f"//{netloc}").hostname
    except ValueError:
        return None


def _is_loopback(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    mapped = getattr(ip, "ipv4_mapped", None)
    return (mapped or ip).is_loopback


class LocalOnlyMiddleware:
    """Pure ASGI middleware so WebSocket handshakes are checked as well."""

    def __init__(
        self,
        app,
        extra_hosts: Optional[Iterable[str]] = None,
        dev_origins: Iterable[str] = DEV_ORIGINS,
    ) -> None:
        self.app = app
        self.extra_hosts = set(allowed_hosts_from_env() if extra_hosts is None else extra_hosts)
        self.dev_origins = set(dev_origins)

    def rejection_reason(self, scope) -> Optional[str]:
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}

        client = scope.get("client")
        if not self.extra_hosts and not (client and _is_loopback(client[0])):
            return "JOC only accepts connections from this computer"

        host = headers.get("host", "")
        if _hostname(host) not in LOOPBACK_HOSTS | self.extra_hosts:
            return "Unrecognized Host header"

        origin = headers.get("origin")
        if origin is not None:
            same_origin = urlsplit(origin).netloc.lower() == host.lower()
            if not same_origin and origin.lower() not in self.dev_origins:
                return "Cross-site requests are not allowed"
        elif headers.get("sec-fetch-site") == "cross-site" and headers.get("sec-fetch-mode") != "navigate":
            return "Cross-site requests are not allowed"
        return None

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return

        reason = self.rejection_reason(scope)
        if reason is None:
            await self.app(scope, receive, send)
        elif scope["type"] == "websocket":
            await receive()  # consume websocket.connect before refusing the handshake
            await send({"type": "websocket.close", "code": 1008, "reason": reason})
        else:
            await JSONResponse({"detail": reason}, status_code=403)(scope, receive, send)
