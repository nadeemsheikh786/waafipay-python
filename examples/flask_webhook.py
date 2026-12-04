"""Minimal Flask webhook endpoint (pip install flask)."""

import os

from flask import Flask, request

from waafipay import WaafiPayError, WebhookEvent

app = Flask(__name__)


@app.post("/waafipay/webhook")
def webhook():
    try:
        event = WebhookEvent.from_request(
            request.get_data(),  # raw bytes, never request.json re-encoded
            request.headers,
            os.environ["WAAFIPAY_WEBHOOK_SECRET"],
        )
    except WaafiPayError:
        return "invalid", 401

    if event.is_approved_payment:
        # Must be idempotent: the same event id can arrive more than once.
        print("paid", event.reference_id, event.amount, event.transaction_id)
    return "ok", 200
