"""Webhook signature verification and parsing."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .errors import SignatureError, WaafiPayError

DEFAULT_TOLERANCE = 300


def sign(secret: str, timestamp: str, event_id: str, raw_body: bytes) -> str:
    """Lowercase hex HMAC-SHA256 of ``{timestamp}.{event_id}.{raw_body}``."""
    message = f"{timestamp}.{event_id}.".encode() + raw_body
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def verify(
    secret: str,
    timestamp: str,
    event_id: str,
    raw_body: bytes,
    signature: str,
    *,
    tolerance: int = DEFAULT_TOLERANCE,
    now: int | None = None,
) -> bool:
    """Check a signature. ``raw_body`` must be the exact bytes received, never re-encoded JSON."""
    if not secret or not event_id or not signature or not timestamp.isdigit():
        return False
    if abs((now if now is not None else int(time.time())) - int(timestamp)) > tolerance:
        return False
    return hmac.compare_digest(sign(secret, timestamp, event_id, raw_body), signature.strip().lower())


@dataclass(frozen=True)
class WebhookEvent:
    id: str
    type: str
    payload: dict[str, Any]

    @classmethod
    def from_request(
        cls, raw_body: bytes, headers: Mapping[str, str], secret: str, *, now: int | None = None
    ) -> WebhookEvent:
        """Verify and parse a webhook request.

        The unsigned ``webhook.test`` ping is returned without a signature check,
        so you can answer it with HTTP 200.
        """
        try:
            payload = json.loads(raw_body)
        except ValueError as exc:
            raise WaafiPayError("Webhook body is not JSON") from exc
        if not isinstance(payload, dict):
            raise WaafiPayError("Webhook body is not a JSON object")

        lower = {k.lower(): v for k, v in headers.items()}
        event_id = lower.get("x-webhook-event-id", "")
        event_type = str(payload.get("event", ""))

        if event_type != "webhook.test" and not verify(
            secret, lower.get("x-webhook-timestamp", ""), event_id, raw_body, lower.get("x-webhook-signature", ""),
            now=now,
        ):
            raise SignatureError("Invalid webhook signature")
        return cls(event_id, event_type, payload)

    @property
    def is_test(self) -> bool:
        return self.type == "webhook.test"

    @property
    def payment(self) -> dict[str, Any]:
        value = self.payload.get("payment")
        return value if isinstance(value, dict) else {}

    @property
    def status(self) -> str:
        """APPROVED, DECLINED, FAILED or CANCELLED."""
        return str(self.payment.get("status", "")).upper()

    @property
    def is_approved_payment(self) -> bool:
        return self.type == "authorization" and self.status == "APPROVED"

    @property
    def reference_id(self) -> str | None:
        """Your own reference. ``payment.order_id`` is WaafiPay's id, not yours."""
        value = self.payment.get("reference_id")
        return None if value is None else str(value)

    @property
    def transaction_id(self) -> str | None:
        value = self.payment.get("transaction_id")
        return None if value is None else str(value)

    @property
    def amount(self) -> str | None:
        value = self.payment.get("amount")
        return None if value is None else str(value)
