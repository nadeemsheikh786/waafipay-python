"""Exceptions raised by the SDK."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .response import Response


class WaafiPayError(Exception):
    """Base class for every error this SDK raises."""


class TransportError(WaafiPayError):
    """The HTTP call failed (no connection, timeout, non-2xx, or not JSON).

    The payment state is UNKNOWN. Query the transaction before you retry a purchase.
    """


class ApiError(WaafiPayError):
    """WaafiPay processed the request and returned a responseCode other than 2001."""

    def __init__(self, response: Response) -> None:
        self.response = response
        super().__init__(
            f"{response.service_name} failed: {response.response_code} "
            f"{response.response_msg} ({response.error_code})"
        )

    @property
    def response_code(self) -> str:
        return self.response.response_code

    @property
    def is_user_abort(self) -> bool:
        """True when the payer cancelled on the hosted page (5306) or did not act in time (5309)."""
        return self.response.response_code in {"5306", "5309"}


class SignatureError(WaafiPayError):
    """A webhook signature is missing, stale or wrong."""
