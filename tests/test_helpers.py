from __future__ import annotations

from decimal import Decimal

import pytest

from waafipay import format_amount, normalize_phone


@pytest.mark.parametrize(
    ("value", "expected"),
    [(10, "10.00"), ("10", "10.00"), ("10.5", "10.50"), (Decimal("0.1"), "0.10"), ("007.25", "7.25"), ("10.500", "10.50")],
)
def test_format_amount(value, expected):
    assert format_amount(value) == expected


@pytest.mark.parametrize("value", ["10.999", "-1", "0", "ten", "10,50", "NaN", "Infinity"])
def test_format_amount_rejects(value):
    with pytest.raises(ValueError):
        format_amount(value)


def test_format_amount_rejects_float():
    # 0.1 + 0.2 is 0.30000000000000004 in binary floating point. Money must not be a float.
    with pytest.raises(TypeError):
        format_amount(0.1 + 0.2)


@pytest.mark.parametrize(
    ("value", "expected"),
    [("252611111111", "252611111111"), ("+252 61 111 1111", "252611111111"), ("00252611111111", "252611111111")],
)
def test_normalize_phone(value, expected):
    assert normalize_phone(value) == expected


@pytest.mark.parametrize("value", ["0611111111", "2526111", "abc"])
def test_normalize_phone_rejects(value):
    with pytest.raises(ValueError):
        normalize_phone(value)
