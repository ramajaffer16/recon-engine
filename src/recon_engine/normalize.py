"""Normalisation of raw field values coming from bank and switch files.

Real-world files disagree on formatting: references arrive with prefixes,
separators and zero padding; amounts carry currency codes and thousands
separators; dates come in several layouts. Everything is normalised here so
the matcher can compare values with plain equality.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

_NON_ALNUM = re.compile(r"[^A-Z0-9]")
_CURRENCY = re.compile(r"^(KES|KSH|USD|EUR|GBP|UGX|TZS)\s*|\s*(KES|KSH|USD|EUR|GBP|UGX|TZS)$")
_REFERENCE_PREFIXES = ("REF", "TXN", "FT")
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d %b %Y", "%Y%m%d")
_CENT = Decimal("0.01")


def normalize_reference(raw: str | None) -> str:
    """Return a canonical form of a transaction reference.

    >>> normalize_reference(" ref-000123/ab ")
    '123AB'
    """
    if not raw:
        return ""
    ref = _NON_ALNUM.sub("", raw.upper())
    for prefix in _REFERENCE_PREFIXES:
        if ref.startswith(prefix) and len(ref) > len(prefix):
            ref = ref[len(prefix):]
            break
    stripped = ref.lstrip("0")
    return stripped or ("0" if ref else "")


def parse_amount(raw: str | int | float | Decimal) -> Decimal:
    """Parse an amount into a Decimal rounded to cents.

    Accepts currency codes, thousands separators and accounting-style
    negatives such as ``(1,200.50)``.
    """
    if isinstance(raw, Decimal):
        value = raw
    elif isinstance(raw, (int, float)):
        value = Decimal(str(raw))
    else:
        text = (raw or "").strip().upper()
        negative = text.startswith("(") and text.endswith(")")
        if negative:
            text = text[1:-1]
        text = _CURRENCY.sub("", text).replace(",", "").replace(" ", "")
        if not text:
            raise ValueError("amount is empty")
        try:
            value = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError(f"invalid amount: {raw!r}") from exc
        if negative:
            value = -value
    if not value.is_finite():
        raise ValueError(f"invalid amount: {raw!r}")
    return value.quantize(_CENT)


def parse_date(raw: str | date) -> date:
    """Parse a date in any of the supported layouts."""
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = (raw or "").strip()
    if not text:
        raise ValueError("date is empty")
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date: {raw!r}")
