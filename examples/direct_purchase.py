"""Direct wallet purchase.

Usage:
    WAAFIPAY_MERCHANT_UID=... WAAFIPAY_API_USER_ID=... WAAFIPAY_API_KEY=... \
    python examples/direct_purchase.py 252611111111 1.00
"""

import sys
from datetime import datetime

from waafipay import ApiError, Client, Config, TransportError

client = Client(Config.from_env())
reference = "DEMO-" + datetime.now().strftime("%Y%m%d%H%M%S")

try:
    print(f"Approve the prompt on {sys.argv[1]} ...")
    response = client.purchase(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "1.00", reference)
    print("Approved:", response.transaction_id if response.is_approved else response.get("state"))
except ApiError as exc:
    print("Declined by WaafiPay:", exc)
except TransportError as exc:
    # The state is unknown. Do not retry blindly: query the reference first.
    print(f"Network problem, check reference {reference}: {exc}")
