from __future__ import annotations

import json

import pytest

from waafipay import SignatureError, WebhookEvent, sign, verify

SECRET = "whsec_test_123"
BODY = b'{"event":"authorization","payment":{"reference_id":"MDLabc","status":"APPROVED"}}'
TS = "1733300000"


def test_known_vector_computed_with_openssl():
    # printf '%s' '1733300000.evt_1.{BODY}' | openssl dgst -sha256 -hmac whsec_test_123
    assert sign(SECRET, TS, "evt_1", BODY) == "01c99cd5ffcf4edba7d5c532c9b444b746a6bbae01bab58586b539b908ef6c2f"


def test_verify():
    sig = sign(SECRET, TS, "evt_1", BODY)
    assert verify(SECRET, TS, "evt_1", BODY, sig, now=1733300010)
    assert verify(SECRET, TS, "evt_1", BODY, sig.upper(), now=1733300010)
    assert not verify(SECRET, TS, "evt_2", BODY, sig, now=1733300010)
    assert not verify("other", TS, "evt_1", BODY, sig, now=1733300010)
    assert not verify(SECRET, TS, "evt_1", BODY + b" ", sig, now=1733300010)
    assert not verify(SECRET, TS, "evt_1", BODY, sig, now=1733300000 + 301)
    assert not verify(SECRET, "abc", "evt_1", BODY, sig, now=1733300010)


def test_reencoded_json_fails():
    sig = sign(SECRET, TS, "evt_1", BODY)
    reencoded = json.dumps(json.loads(BODY)).encode()  # adds spaces after ":" and ","
    assert not verify(SECRET, TS, "evt_1", reencoded, sig, now=1733300010)


def test_from_request():
    body = json.dumps({
        "event": "authorization",
        "payment": {"transaction_id": "T9", "reference_id": "INV-1", "amount": "25.00", "currency": "USD", "status": "APPROVED"},
    }).encode()
    headers = {
        "X-Webhook-Timestamp": TS,
        "X-Webhook-Event-Id": "evt_9",
        "X-Webhook-Signature": sign(SECRET, TS, "evt_9", body),
    }
    event = WebhookEvent.from_request(body, headers, SECRET, now=1733300001)
    assert event.is_approved_payment
    assert (event.id, event.reference_id, event.transaction_id, event.amount) == ("evt_9", "INV-1", "T9", "25.00")


def test_from_request_bad_signature():
    with pytest.raises(SignatureError):
        WebhookEvent.from_request(BODY, {"x-webhook-timestamp": TS, "x-webhook-event-id": "e", "x-webhook-signature": "bad"}, SECRET)


def test_test_ping_needs_no_signature():
    event = WebhookEvent.from_request(b'{"event":"webhook.test","message":"hi"}', {}, SECRET)
    assert event.is_test
    assert not event.is_approved_payment
