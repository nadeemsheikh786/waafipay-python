"""HTTP transport. The default uses only the standard library."""

from __future__ import annotations

import ssl
import urllib.error
import urllib.request
from typing import Protocol

from .errors import TransportError


class Transport(Protocol):
    """Sends one JSON POST and returns the raw body. Implement it to use requests or httpx."""

    def post_json(self, url: str, body: bytes, timeout: float) -> bytes: ...


class UrllibTransport:
    """Default transport based on urllib. TLS certificates are always verified."""

    def __init__(self, context: ssl.SSLContext | None = None) -> None:
        self._context = context or ssl.create_default_context()

    def post_json(self, url: str, body: bytes, timeout: float) -> bytes:
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout, context=self._context) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            raise TransportError(f"Unexpected HTTP status {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise TransportError(f"Connection error: {exc}") from exc
