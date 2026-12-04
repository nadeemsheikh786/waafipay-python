"""Input normalisation that WaafiPay is strict about."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_REFERENCE = re.compile(r"^[A-Za-z0-9._-]+$")


def format_amount(amount: str | int | Decimal) -> str:
    """Return the amount with exactly 2 decimals, for example ``"10.50"``.

    WaafiPay TRUNCATES extra decimals, so values with more than 2 decimals are rejected.
    Floats are rejected too: use ``Decimal`` or ``str`` for money.
    """
    if isinstance(amount, float) or isinstance(amount, bool):
        raise TypeError("Use str, int or Decimal for money, not float")
    try:
        value = Decimal(str(amount).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid amount {amount!r}") from exc
    if not value.is_finite() or value <= 0:
        raise ValueError(f"Amount must be a positive number, got {amount!r}")
    if value % Decimal("0.01") != 0:
        raise ValueError(f"Amount {amount!r} has more than 2 decimals")
    return f"{value:.2f}"


def normalize_phone(phone: str) -> str:
    """Return the wallet number in WaafiPay format: digits only, no ``+``, no leading zeros."""
    digits = re.sub(r"\D+", "", phone)
    if digits.startswith("00"):
        digits = digits[2:]
    if not 10 <= len(digits) <= 15 or digits.startswith("0"):
        raise ValueError("Wallet number must be in international format, for example 252611111111")
    return digits


def check_reference(value: str, min_len: int = 1, max_len: int = 50) -> str:
    if not _REFERENCE.match(value) or not min_len <= len(value) <= max_len:
        raise ValueError(
            f"Reference {value!r} must be {min_len}-{max_len} characters of letters, digits, '.', '_' or '-'"
        )
    return value


def check_currency(currency: str) -> str:
    currency = currency.strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("Currency must be a 3-letter ISO 4217 code")
    return currency


def check_https_url(url: str) -> str:
    if not url.startswith("https://") or len(url) > 255:
        raise ValueError("Callback and webhook URLs must be HTTPS and at most 255 characters")
    return url


def clean_description(text: str, max_len: int = 255) -> str:
    return re.sub(r"<[^>]*>", "", text).strip()[:max_len]
