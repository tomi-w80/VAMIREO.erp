"""Herkunftsprüfung für ändernde Anfragen (HL-505).

Ist ``LH_PUBLIC_URL`` gesetzt, weist die API ändernde Anfragen (POST, PUT, PATCH, DELETE) ab,
deren ``Origin``-Header eine andere Herkunft als diese Adresse nennt. Das ergänzt den CSRF-Schutz
(Cookie mit ``SameSite=Strict`` und ``X-CSRF-Token``). Anfragen ohne ``Origin`` (z. B. Aufrufe
von Diensten) bleiben erlaubt; dort greifen Anmeldung bzw. Signatur.
"""

import json
from urllib.parse import urlsplit

from starlette.types import ASGIApp, Receive, Scope, Send

UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def origin_of(url: str) -> str:
    """``https://Doku.Example.org:443/pfad`` → ``https://doku.example.org``."""
    parts = urlsplit(url.strip())
    scheme, host = parts.scheme.lower(), (parts.hostname or "").lower()
    default = {"http": 80, "https": 443}.get(scheme)
    port = f":{parts.port}" if parts.port and parts.port != default else ""
    return f"{scheme}://{host}{port}"


class OriginCheckMiddleware:
    def __init__(self, app: ASGIApp, public_url: str) -> None:
        self.app = app
        self.allowed = origin_of(public_url) if public_url else None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self.allowed and scope["type"] == "http" and scope["method"] in UNSAFE:
            origin = dict(scope["headers"]).get(b"origin")
            if origin is not None and origin_of(origin.decode("latin-1")) != self.allowed:
                body = json.dumps({"detail": "Anfrage von fremder Herkunft abgewiesen."}).encode()
                await send(
                    {
                        "type": "http.response.start",
                        "status": 403,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                            (b"cache-control", b"no-store"),
                        ],
                    }
                )
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)
