# waafipay-sdk (Python)

Typed, dependency-free Python SDK for the [WaafiPay](https://docs.waafipay.com/) payment API:
mobile wallet purchases (EVC Plus, ZAAD, SAHAL), pre-authorization, the Hosted Payment Page,
refunds and signed webhooks.

Author: **Nadeem Sheikh**. License: MIT.

- Python 3.10+, standard library only (bring your own `requests` or `httpx` through the `Transport` protocol).
- Money is `str`, `int` or `Decimal`. Floats are rejected, and so are amounts with more than 2 decimals,
  because WaafiPay silently truncates them.
- 44 pytest tests, no network needed.

## Install

```bash
pip install waafipay-sdk
```

## Quick start

```python
from waafipay import Client, Config

client = Client(Config(
    merchant_uid="M1234567",
    api_user_id="7654321",
    api_key="API-...",
    store_id=1234567,   # only for HPP_* and WEBHOOK_* calls
    hpp_key="HPP-...",
    sandbox=True,
))

# Direct wallet purchase: returns after the payer approves on the phone.
response = client.purchase("+252 61 111 1111", "25.00", "INV-1001")
if response.is_approved:
    print(response.transaction_id)
```

## Hosted Payment Page

```python
response = client.hosted_purchase(
    "252611111111", "25.00", "ORDER-1001",
    success_url="https://shop.example.com/return?ref=ORDER-1001",
    failure_url="https://shop.example.com/return?ref=ORDER-1001",
)
redirect_to(response.get("hppUrl"))

# On the return page. Never trust the redirect itself:
client.transaction_info("ORDER-1001").is_approved
```

## Webhooks

```python
from waafipay import WebhookEvent

event = WebhookEvent.from_request(request.get_data(), request.headers, secret)
if event.is_approved_payment:
    mark_order_paid(event.reference_id, event.amount, event.transaction_id)
```

The signature is HMAC-SHA256 over `"{X-Webhook-Timestamp}.{X-Webhook-Event-Id}.{raw body}"`.
Pass the raw bytes. A decoded and re-encoded body has different bytes and fails the check.

## All calls

| Method | WaafiPay service |
|---|---|
| `purchase()` | `API_PURCHASE` |
| `preauthorize()`, `commit()`, `cancel()` | `API_PREAUTHORIZE`, `_COMMIT`, `_CANCEL` |
| `reverse()` | `API_REVERSAL` |
| `hosted_purchase()` | `HPP_PURCHASE` |
| `transaction_info()` | `HPP_GETTRANINFO` |
| `refund()` | `HPP_REFUNDPURCHASE` |
| `register_webhook()`, `list_webhooks()`, `update_webhook()`, `delete_webhook()` | `WEBHOOK_*` |
| `send(service_name, params)` | any other service |

## Errors

| Exception | Meaning | What to do |
|---|---|---|
| `ApiError` | WaafiPay answered with a code other than 2001. | Show a decline. `is_user_abort` is true for 5306 and 5309. |
| `TransportError` | No answer, non-2xx, or not JSON. | The payment state is **unknown**. Call `transaction_info()` before you retry. |
| `ValueError` / `TypeError` | Bad input. | Fix the input. No request was sent. |

## Tests

```bash
pip install -e ".[dev]"
pytest
```

## Related

- `moodle-paygw_waafipay`: Moodle payment gateway built on the same API.
- `waafipay-php`: the same SDK for PHP.
