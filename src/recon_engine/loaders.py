"""Load transactions from CSV or JSON files with row-level validation.

Bad rows never abort a load. Each one is recorded as a ``RowError`` with its
line number so operators can fix the source file, while the valid rows are
still reconciled.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from .models import Transaction
from .normalize import normalize_reference, parse_amount, parse_date

# Canonical field -> accepted column names (case-insensitive).
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "txn_id": ("txn_id", "id", "transaction_id", "trans_id"),
    "reference": ("reference", "ref", "rrn", "narration_ref"),
    "amount": ("amount", "amt", "value"),
    "txn_date": ("txn_date", "date", "value_date", "posting_date"),
    "description": ("description", "narration", "details"),
}
REQUIRED_FIELDS = ("txn_id", "amount", "txn_date")


@dataclass(frozen=True)
class RowError:
    line: int
    message: str


@dataclass
class LoadResult:
    transactions: list[Transaction] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)


class SchemaError(ValueError):
    """Raised when a file is missing a required column entirely."""


def resolve_columns(headers: Iterable[str]) -> dict[str, str]:
    """Map canonical field names to the actual header names in a file."""
    lookup = {h.strip().lower(): h for h in headers if h}
    mapping: dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in lookup:
                mapping[canonical] = lookup[alias]
                break
    missing = [f for f in REQUIRED_FIELDS if f not in mapping]
    if missing:
        raise SchemaError(f"missing required column(s): {', '.join(missing)}")
    return mapping


def parse_row(row: Mapping[str, Any], columns: Mapping[str, str], source: str) -> Transaction:
    def get(name: str) -> Any:
        col = columns.get(name)
        return row.get(col) if col else None

    txn_id = str(get("txn_id") or "").strip()
    if not txn_id:
        raise ValueError("txn_id is empty")
    raw_ref = get("reference")
    return Transaction(
        txn_id=txn_id,
        reference=normalize_reference(str(raw_ref) if raw_ref is not None else ""),
        amount=parse_amount(get("amount")),
        txn_date=parse_date(get("txn_date")),
        source=source,
        description=str(get("description") or "").strip(),
    )


def _load_rows(rows: Iterable[tuple[int, Mapping[str, Any]]], headers: Iterable[str], source: str) -> LoadResult:
    columns = resolve_columns(headers)
    result = LoadResult()
    for line, row in rows:
        try:
            result.transactions.append(parse_row(row, columns, source))
        except (ValueError, TypeError) as exc:
            result.errors.append(RowError(line=line, message=str(exc)))
    return result


def load_csv(path: str | Path, source: str | None = None) -> LoadResult:
    path = Path(path)
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise SchemaError(f"{path} has no header row")
        # Line 1 is the header, so data rows start at line 2.
        rows = list(enumerate(reader, start=2))
        return _load_rows(rows, reader.fieldnames, source or path.stem)


def load_json(path: str | Path, source: str | None = None) -> LoadResult:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "transactions" in data:
        data = data["transactions"]
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise SchemaError(f"{path} must contain a list of transaction objects")
    headers = {key for record in data for key in record}
    rows = list(enumerate(data, start=1))
    return _load_rows(rows, headers, source or path.stem)


def load_file(path: str | Path, source: str | None = None) -> LoadResult:
    suffix = Path(path).suffix.lower()
    if suffix == ".csv":
        return load_csv(path, source)
    if suffix == ".json":
        return load_json(path, source)
    raise SchemaError(f"unsupported file type: {suffix or '(none)'}")
