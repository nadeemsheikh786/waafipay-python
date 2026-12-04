"""Decoded WaafiPay response."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SUCCESS = "2001"


@dataclass(frozen=True)
class Response:
    """A WaafiPay response.

    ``response_code == "2001"`` only means the request was processed.
    Use :attr:`is_approved` to know if money moved.
    """

    service_name: str
    response_code: str
    error_code: str
    response_msg: str
    params: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_dict(cls, service_name: str, data: dict[str, Any]) -> Response:
        params = data.get("params")
        return cls(
            service_name=service_name,
            response_code=str(data.get("responseCode", "")),
            error_code=str(data.get("errorCode", "")),
            response_msg=str(data.get("responseMsg", "")),
            params=params if isinstance(params, dict) else {},
            raw=data,
        )

    @property
    def is_processed(self) -> bool:
        return self.response_code == SUCCESS

    @property
    def is_approved(self) -> bool:
        """True when the transaction state is approved.

        WaafiPay is not consistent: API_PURCHASE has ``state: "APPROVED"``,
        HPP_GETTRANINFO has ``status: "Approved"``, commits return ``"approved"``.
        """
        if not self.is_processed:
            return False
        state = self.params.get("state") or self.params.get("status") or self.params.get("tranStatusDesc")
        return isinstance(state, str) and state.strip().lower() == "approved"

    @property
    def transaction_id(self) -> str | None:
        value = self.params.get("transactionId")
        return None if value is None else str(value)

    def get(self, key: str, default: Any = None) -> Any:
        return self.params.get(key, default)
