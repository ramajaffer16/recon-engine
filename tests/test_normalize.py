from datetime import date
from decimal import Decimal

import pytest

from recon_engine.normalize import normalize_reference, parse_amount, parse_date


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("ABC123", "ABC123"),
        (" ref-000123/ab ", "123AB"),
        ("TXN 0045", "45"),
        ("FT24-001", "24001"),
        ("0000", "0"),
        ("", ""),
        (None, ""),
        ("REF", "REF"),  # prefix alone is kept, not stripped to nothing
    ],
)
def test_normalize_reference(raw, expected):
    assert normalize_reference(raw) == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("1200", Decimal("1200.00")),
        ("1,200.5", Decimal("1200.50")),
        ("KES 3,000", Decimal("3000.00")),
        ("450.75 USD", Decimal("450.75")),
        ("(1,200.50)", Decimal("-1200.50")),
        ("-15", Decimal("-15.00")),
        (99.999, Decimal("100.00")),
        (7, Decimal("7.00")),
    ],
)
def test_parse_amount(raw, expected):
    assert parse_amount(raw) == expected


@pytest.mark.parametrize("raw", ["", "abc", "12..3", "NaN"])
def test_parse_amount_rejects_bad_input(raw):
    with pytest.raises(ValueError):
        parse_amount(raw)


@pytest.mark.parametrize(
    "raw",
    ["2026-03-05", "05/03/2026", "05-03-2026", "2026/03/05", "05 Mar 2026", "20260305"],
)
def test_parse_date_formats(raw):
    assert parse_date(raw) == date(2026, 3, 5)


def test_parse_date_rejects_garbage():
    with pytest.raises(ValueError):
        parse_date("next tuesday")
