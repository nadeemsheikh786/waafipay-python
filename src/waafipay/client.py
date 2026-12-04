"""WaafiPay API client."""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import IntEnum
from typing import Any, Callable

from .errors import ApiError, TransportError
from .helpers import (
    check_currency,
    check_https_url,
    check_reference,
    clean_description,
    format_amount,
    normalize_phone,
)
from .response import Response
from .transport import Transport, UrllibTransport

SANDBOX_URL = "https://sandbox.waafipay.com/asm"
LIVE_URL = "https://api.waafipay.net/asm"

Money = str | int | Decimal


class HppResponseFormat(IntEnum):
    """How the hosted page sends the result to your callback (hppRespDataFormat).

    Prefer GET: a cross-site POST arrives without SameSite=Lax session cookies.
    """

    POST = 1
    GET = 2
    RESULT_TOKEN = 4


@dataclass(frozen=True)
class Config:
    """Merchant credentials.

    API_* services use ``api_user_id`` and ``api_key``.
    HPP_* and WEBHOOK_* services use ``store_id`` and ``hpp_key``.
    """

    merchant_uid: str
    api_user_id: str | None = None
    api_key: str | None = None
    store_id: int | None = None
    hpp_key: str | None = None
    sandbox: bool = True
    timeout: float = 90.0

    def __post_init__(self) -> None:
        if not self.merchant_uid:
            raise ValueError("merchant_uid is required")

    @property
    def endpoint(self) -> str:
        return SANDBOX_URL if self.sandbox else LIVE_URL

    @classmethod
    def from_env(cls) -> Config:
        """Read WAAFIPAY_MERCHANT_UID, WAAFIPAY_API_USER_ID, WAAFIPAY_API_KEY,
        WAAFIPAY_STORE_ID, WAAFIPAY_HPP_KEY and WAAFIPAY_SANDBOX."""
        store_id = os.environ.get("WAAFIPAY_STORE_ID")
        return cls(
            merchant_uid=os.environ.get("WAAFIPAY_MERCHANT_UID", ""),
            api_user_id=os.environ.get("WAAFIPAY_API_USER_ID") or None,
            api_key=os.environ.get("WAAFIPAY_API_KEY") or None,
            store_id=int(store_id) if store_id else None,
            hpp_key=os.environ.get("WAAFIPAY_HPP_KEY") or None,
            sandbox=os.environ.get("WAAFIPAY_SANDBOX", "true").lower() not in {"0", "false", "no"},
        )


class Client:
    """WaafiPay client.

    Methods return a :class:`Response` when WaafiPay answers with responseCode 2001.
    They raise :class:`ApiError` for any other code and :class:`TransportError`
    when the call itself fails.
    """

    def __init__(
        self,
        config: Config,
        transport: Transport | None = None,
        request_id_factory: Callable[[], str] | None = None,
    ) -> None:
        self.config = config
        self._transport = transport or UrllibTransport()
        self._request_id = request_id_factory or (lambda: str(uuid.uuid4()))

    # ------------------------------------------------------------------ Direct API (mobile wallet).

    def purchase(
        self,
        phone: str,
        amount: Money,
        reference_id: str,
        *,
        invoice_id: str | None = None,
        currency: str = "USD",
        description: str = "",
    ) -> Response:
        """API_PURCHASE. Returns after the payer approves or declines on the phone."""
        return self.send("API_PURCHASE", {
            **self._api_credentials(),
            "paymentMethod": "MWALLET_ACCOUNT",
            "payerInfo": {"accountNo": normalize_phone(phone)},
            "transactionInfo": {
                "referenceId": check_reference(reference_id),
                "invoiceId": check_reference(invoice_id or reference_id),
                "amount": format_amount(amount),
                "currency": check_currency(currency),
                "description": clean_description(description),
            },
        })

    def preauthorize(
        self, phone: str, amount: Money, reference_id: str, *, currency: str = "USD", description: str = ""
    ) -> Response:
        """API_PREAUTHORIZE. Hold funds; commit or cancel later with the transaction id."""
        info: dict[str, Any] = {
            "referenceId": check_reference(reference_id, 10, 30),
            "amount": format_amount(amount),
            "currency": check_currency(currency),
        }
        if description:
            info["description"] = clean_description(description, 100)
        return self.send("API_PREAUTHORIZE", {
            **self._api_credentials(),
            "paymentMethod": "MWALLET_ACCOUNT",
            "payerInfo": {"accountNo": normalize_phone(phone)},
            "transactionInfo": info,
        })

    def commit(self, transaction_id: str, description: str = "Commit") -> Response:
        """API_PREAUTHORIZE_COMMIT."""
        return self.send("API_PREAUTHORIZE_COMMIT", {
            **self._api_credentials(), "transactionId": transaction_id, "description": description,
        })

    def cancel(self, transaction_id: str, description: str = "Cancel") -> Response:
        """API_PREAUTHORIZE_CANCEL."""
        return self.send("API_PREAUTHORIZE_CANCEL", {
            **self._api_credentials(), "transactionId": transaction_id, "description": description,
        })

    def reverse(self, transaction_id: str, description: str = "Reversal") -> Response:
        """API_REVERSAL. Only for purchases less than 24 hours old and not settled."""
        return self.send("API_REVERSAL", {
            **self._api_credentials(), "transactionId": transaction_id, "description": description,
        })

    # ------------------------------------------------------------------ Hosted Payment Page.

    def hosted_purchase(
        self,
        phone: str,
        amount: Money,
        reference_id: str,
        *,
        success_url: str,
        failure_url: str,
        currency: str = "USD",
        description: str = "",
        response_format: HppResponseFormat = HppResponseFormat.GET,
    ) -> Response:
        """HPP_PURCHASE. Redirect the customer to ``response.get("hppUrl")``.

        Do not trust the redirect back. Confirm with :meth:`transaction_info` or a webhook.
        """
        response = self.send("HPP_PURCHASE", {
            **self._hpp_credentials(),
            "paymentMethod": "MWALLET_ACCOUNT",
            "payerInfo": {"subscriptionId": normalize_phone(phone)},
            "hppSuccessCallbackUrl": check_https_url(success_url),
            "hppFailureCallbackUrl": check_https_url(failure_url),
            "hppRespDataFormat": int(response_format),
            "transactionInfo": {
                "referenceId": check_reference(reference_id),
                "amount": format_amount(amount),
                "currency": check_currency(currency),
                "description": clean_description(description),
            },
        })
        if not response.get("hppUrl"):
            raise TransportError("HPP_PURCHASE response has no hppUrl")
        return response

    def transaction_info(self, reference_id: str) -> Response:
        """HPP_GETTRANINFO. Final status of a payment by your reference."""
        return self.send("HPP_GETTRANINFO", {**self._hpp_credentials(), "referenceId": check_reference(reference_id)})

    def refund(
        self, transaction_id: str, amount: Money, *, reference_id: str | None = None, description: str = ""
    ) -> Response:
        """HPP_REFUNDPURCHASE. Full or partial refund."""
        params: dict[str, Any] = {
            **self._hpp_credentials(),
            "amount": format_amount(amount),
            "transactionId": transaction_id,
        }
        if reference_id is not None:
            params["referenceId"] = check_reference(reference_id)
        if description:
            params["description"] = clean_description(description)
        return self.send("HPP_REFUNDPURCHASE", params)

    # ------------------------------------------------------------------ Webhook management.

    def register_webhook(self, url: str, event_type: str = "authorization", description: str = "") -> Response:
        """WEBHOOK_REGISTER. Store ``response.get("secret")`` safely: it is returned only now."""
        return self.send("WEBHOOK_REGISTER", {
            **self._hpp_credentials(), "url": check_https_url(url), "eventType": event_type, "description": description,
        })

    def list_webhooks(self) -> Response:
        return self.send("WEBHOOK_LIST", self._hpp_credentials())

    def update_webhook(self, webhook_id: str, url: str, description: str = "") -> Response:
        """WEBHOOK_UPDATE. A new URL rotates the secret."""
        return self.send("WEBHOOK_UPDATE", {
            **self._hpp_credentials(), "webhookId": webhook_id, "url": check_https_url(url), "description": description,
        })

    def delete_webhook(self, webhook_id: str) -> Response:
        return self.send("WEBHOOK_DELETE", {**self._hpp_credentials(), "webhookId": webhook_id})

    # ------------------------------------------------------------------ Low level.

    def send(self, service_name: str, service_params: dict[str, Any]) -> Response:
        """Send any service. Use it for services this SDK does not wrap yet."""
        body = {
            "schemaVersion": "1.0",
            "requestId": self._request_id(),
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
            "channelName": "WEB",
            "serviceName": service_name,
            "serviceParams": service_params,
        }
        raw = self._transport.post_json(
            self.config.endpoint, json.dumps(body, separators=(",", ":")).encode(), self.config.timeout
        )
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeDecodeError) as exc:
            raise TransportError(f"{service_name}: response is not valid JSON") from exc
        if not isinstance(data, dict):
            raise TransportError(f"{service_name}: response is not a JSON object")

        response = Response.from_dict(service_name, data)
        if not response.is_processed:
            raise ApiError(response)
        return response

    def _api_credentials(self) -> dict[str, str]:
        c = self.config
        if not c.api_user_id or not c.api_key:
            raise ValueError("api_user_id and api_key are required for API_* services")
        return {"merchantUid": c.merchant_uid, "apiUserId": c.api_user_id, "apiKey": c.api_key}

    def _hpp_credentials(self) -> dict[str, Any]:
        c = self.config
        if c.store_id is None or not c.hpp_key:
            raise ValueError("store_id and hpp_key are required for HPP_* and WEBHOOK_* services")
        return {"merchantUid": c.merchant_uid, "storeId": c.store_id, "hppKey": c.hpp_key}
