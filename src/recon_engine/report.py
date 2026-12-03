"""Summaries and exports of a reconciliation result."""

from __future__ import annotations

import csv
import json
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from .models import ExceptionType, ReconResult


@dataclass(frozen=True)
class Summary:
    left_count: int
    right_count: int
    matched: int
    by_match_type: dict[str, int]
    by_exception_type: dict[str, int]
    unmatched_left_value: Decimal
    unmatched_right_value: Decimal
    net_mismatch_value: Decimal

    @property
    def match_rate(self) -> float:
        """Share of left-side transactions that found a counterpart."""
        return self.matched / self.left_count if self.left_count else 1.0

    def to_dict(self) -> dict:
        return {
            "left_count": self.left_count,
            "right_count": self.right_count,
            "matched": self.matched,
            "match_rate": round(self.match_rate, 4),
            "by_match_type": self.by_match_type,
            "by_exception_type": self.by_exception_type,
            "unmatched_left_value": str(self.unmatched_left_value),
            "unmatched_right_value": str(self.unmatched_right_value),
            "net_mismatch_value": str(self.net_mismatch_value),
        }


def summarize(result: ReconResult, left_count: int, right_count: int) -> Summary:
    def total(kind: ExceptionType) -> Decimal:
        return sum((e.transaction.amount for e in result.exceptions_of(kind)), Decimal("0.00"))

    mismatch = sum(
        (e.transaction.amount - e.counterpart.amount
         for e in result.exceptions_of(ExceptionType.AMOUNT_MISMATCH) if e.counterpart),
        Decimal("0.00"),
    )
    return Summary(
        left_count=left_count,
        right_count=right_count,
        matched=len(result.matches),
        by_match_type=dict(Counter(m.match_type.value for m in result.matches)),
        by_exception_type=dict(Counter(e.kind.value for e in result.exceptions)),
        unmatched_left_value=total(ExceptionType.MISSING_IN_RIGHT),
        unmatched_right_value=total(ExceptionType.MISSING_IN_LEFT),
        net_mismatch_value=mismatch,
    )


def format_summary(summary: Summary) -> str:
    lines = [
        "Reconciliation summary",
        "======================",
        f"Left transactions : {summary.left_count}",
        f"Right transactions: {summary.right_count}",
        f"Matched           : {summary.matched} ({summary.match_rate:.1%} of left)",
    ]
    for kind, count in sorted(summary.by_match_type.items()):
        lines.append(f"  - {kind:<12}: {count}")
    if summary.by_exception_type:
        lines.append("Exceptions:")
        for kind, count in sorted(summary.by_exception_type.items()):
            lines.append(f"  - {kind:<16}: {count}")
    else:
        lines.append("Exceptions        : none, fully reconciled")
    lines += [
        f"Unmatched value (left only) : {summary.unmatched_left_value}",
        f"Unmatched value (right only): {summary.unmatched_right_value}",
        f"Net amount mismatch         : {summary.net_mismatch_value}",
    ]
    return "\n".join(lines)


EXCEPTION_COLUMNS = [
    "exception_type", "source", "txn_id", "reference", "amount", "txn_date",
    "counterpart_source", "counterpart_txn_id", "counterpart_amount", "detail",
]


def write_exceptions_csv(result: ReconResult, path: str | Path) -> int:
    """Write every exception to a CSV work-queue. Returns the row count."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(EXCEPTION_COLUMNS)
        for exc in result.exceptions:
            t, c = exc.transaction, exc.counterpart
            writer.writerow([
                exc.kind.value, t.source, t.txn_id, t.reference, str(t.amount), t.txn_date.isoformat(),
                c.source if c else "", c.txn_id if c else "", str(c.amount) if c else "", exc.detail,
            ])
    return len(result.exceptions)


def summary_json(summary: Summary) -> str:
    return json.dumps(summary.to_dict(), indent=2, sort_keys=True)
