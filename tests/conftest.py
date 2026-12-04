from __future__ import annotations

import json
from typing import Any

import pytest

from waafipay import Client, Config


class FakeTransport:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self._responses: list[bytes] = []

    def will_return(self, params: dict[str, Any], code: str = "2001", msg: str = "RCS_SUCCESS") -> FakeTransport:
        self._responses.append(json.dumps({
            "schemaVersion": "1.0",
            "timestamp": "2026-12-04 10:00:00",
            "responseId": "1",
            "responseCode": code,
            "errorCode": "0" if code == "2001" else "E10205",
            "responseMsg": msg,
            "params": params,
        }).encode())
        return self

    def will_return_raw(self, body: bytes) -> FakeTransport:
        self._responses.append(body)
        return self

    def post_json(self, url: str, body: bytes, timeout: float) -> bytes:
        self.requests.append({"url": url, "body": json.loads(body), "timeout": timeout})
        if not self._responses:
            raise AssertionError("no fake response queued")
        return self._responses.pop(0)

    @property
    def last_params(self) -> dict[str, Any]:
        return self.requests[-1]["body"]["serviceParams"]


@pytest.fixture
def fake() -> FakeTransport:
    return FakeTransport()


@pytest.fixture
def client(fake: FakeTransport) -> Client:
    config = Config(
        merchant_uid="M1234567",
        api_user_id="7654321",
        api_key="API-TEST-KEY-0000000000",
        store_id=1234567,
        hpp_key="HPP-TEST-KEY-0000000000",
    )
    return Client(config, transport=fake, request_id_factory=lambda: "req-1")
