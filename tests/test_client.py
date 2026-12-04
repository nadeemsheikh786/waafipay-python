from __future__ import annotations

import re
from decimal import Decimal

import pytest

from waafipay import LIVE_URL, SANDBOX_URL, ApiError, Client, Config, HppResponseFormat, TransportError


def test_purchase_sends_documented_envelope(client, fake):
    fake.will_return({"state": "APPROVED", "transactionId": "9001", "txAmount": "5.00"})

    response = client.purchase("+252 61 111 1111", "5", "INV-1001", description="<b>Order</b> 1001")

    assert response.is_approved
    assert response.transaction_id == "9001"
    req = fake.requests[0]
    assert req["url"] == SANDBOX_URL
    assert req["timeout"] == 90.0
    body = req["body"]
    assert body["schemaVersion"] == "1.0"
    assert body["requestId"] == "req-1"
    assert body["channelName"] == "WEB"
    assert body["serviceName"] == "API_PURCHASE"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}", body["timestamp"])
    assert fake.last_params == {
        "merchantUid": "M1234567",
        "apiUserId": "7654321",
        "apiKey": "API-TEST-KEY-0000000000",
        "paymentMethod": "MWALLET_ACCOUNT",
        "payerInfo": {"accountNo": "252611111111"},
        "transactionInfo": {
            "referenceId": "INV-1001",
            "invoiceId": "INV-1001",
            "amount": "5.00",
            "currency": "USD",
            "description": "Order 1001",
        },
    }


def test_declined_state_is_not_approved(client, fake):
    fake.will_return({"state": "DECLINED"})
    assert not client.purchase("252611111111", "5", "INV-1").is_approved


def test_error_code_raises_api_error(client, fake):
    fake.will_return({}, "5206", "Payment Failed")
    with pytest.raises(ApiError) as info:
        client.purchase("252611111111", "5", "INV-1")
    assert info.value.response_code == "5206"
    assert not info.value.is_user_abort
    assert "API_PURCHASE" in str(info.value)


@pytest.mark.parametrize("code", ["5306", "5309"])
def test_user_abort_codes(client, fake, code):
    fake.will_return({}, code, "abort")
    with pytest.raises(ApiError) as info:
        client.transaction_info("INV-1")
    assert info.value.is_user_abort


def test_non_json_response_raises_transport_error(client, fake):
    fake.will_return_raw(b"<html>502 Bad Gateway</html>")
    with pytest.raises(TransportError):
        client.transaction_info("INV-1")


def test_hosted_purchase(client, fake):
    fake.will_return({"hppUrl": "https://sandbox.waafipay.com/hpp/x", "orderId": "77"})

    response = client.hosted_purchase(
        "252611111111", Decimal("12.5"), "INV-1",
        success_url="https://shop.test/ok", failure_url="https://shop.test/fail",
    )

    assert response.get("hppUrl") == "https://sandbox.waafipay.com/hpp/x"
    params = fake.last_params
    assert fake.requests[0]["body"]["serviceName"] == "HPP_PURCHASE"
    assert params["storeId"] == 1234567
    assert params["hppKey"] == "HPP-TEST-KEY-0000000000"
    assert "apiKey" not in params
    assert params["payerInfo"] == {"subscriptionId": "252611111111"}
    assert params["hppRespDataFormat"] == HppResponseFormat.GET == 2
    assert params["transactionInfo"]["amount"] == "12.50"
    assert "invoiceId" not in params["transactionInfo"]


def test_hosted_purchase_rejects_http_callback(client, fake):
    with pytest.raises(ValueError):
        client.hosted_purchase("252611111111", 1, "INV-1", success_url="http://x.test", failure_url="https://x.test")
    assert fake.requests == []


def test_hosted_purchase_without_url_raises(client, fake):
    fake.will_return({"orderId": "77"})
    with pytest.raises(TransportError):
        client.hosted_purchase("252611111111", 1, "INV-1", success_url="https://x.test", failure_url="https://x.test")


def test_transaction_info_title_case_status(client, fake):
    fake.will_return({"status": "Approved", "transactionId": "55"})
    assert client.transaction_info("INV-1").is_approved
    assert fake.last_params == {
        "merchantUid": "M1234567", "storeId": 1234567, "hppKey": "HPP-TEST-KEY-0000000000", "referenceId": "INV-1",
    }


def test_preauthorize_reference_length(client):
    with pytest.raises(ValueError):
        client.preauthorize("252611111111", 1, "SHORT")


def test_preauthorize_commit_cancel(client, fake):
    fake.will_return({"state": "APPROVED", "transactionId": "T1"})
    fake.will_return({"state": "approved", "transactionId": "T1"})
    fake.will_return({"state": "approved", "transactionId": "T1"})

    hold = client.preauthorize("252611111111", "20", "BOOKING-0001")
    assert "invoiceId" not in fake.last_params["transactionInfo"]
    assert client.commit(hold.transaction_id).is_approved
    assert list(fake.last_params) == ["merchantUid", "apiUserId", "apiKey", "transactionId", "description"]
    assert client.cancel("T1").is_approved
    assert fake.requests[2]["body"]["serviceName"] == "API_PREAUTHORIZE_CANCEL"


def test_refund_partial(client, fake):
    fake.will_return({"state": "approved"})
    client.refund("9001", "2.5")
    assert fake.last_params == {
        "merchantUid": "M1234567", "storeId": 1234567, "hppKey": "HPP-TEST-KEY-0000000000",
        "amount": "2.50", "transactionId": "9001",
    }


def test_register_webhook(client, fake):
    fake.will_return({"secret": "whsec_1", "webhookId": "wh_1"})
    assert client.register_webhook("https://shop.test/hook").get("secret") == "whsec_1"
    assert fake.requests[0]["body"]["serviceName"] == "WEBHOOK_REGISTER"


def test_missing_credentials_fail_before_network(fake):
    client = Client(Config("M1234567"), transport=fake)
    with pytest.raises(ValueError):
        client.purchase("252611111111", 1, "INV-1")
    assert fake.requests == []


def test_live_endpoint():
    assert Config("M1", sandbox=False).endpoint == LIVE_URL


def test_default_request_id_is_uuid4(fake):
    fake.will_return({"status": "Approved"})
    Client(Config("M1", store_id=1, hpp_key="k"), transport=fake).transaction_info("INV-1")
    assert re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", fake.requests[0]["body"]["requestId"]
    )


def test_from_env(monkeypatch):
    monkeypatch.setenv("WAAFIPAY_MERCHANT_UID", "M5")
    monkeypatch.setenv("WAAFIPAY_STORE_ID", "42")
    monkeypatch.setenv("WAAFIPAY_HPP_KEY", "k")
    monkeypatch.setenv("WAAFIPAY_SANDBOX", "false")
    config = Config.from_env()
    assert (config.merchant_uid, config.store_id, config.sandbox) == ("M5", 42, False)
