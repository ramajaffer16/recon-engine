"""Core data types shared across the engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum


@dataclass(frozen=True)
class Transaction:
    """A single normalised transaction from one side of a reconciliation."""

    txn_id: str
    reference: str
    amount: Decimal
    txn_date: date
    source: str
    description: str = ""


class MatchType(str, Enum):
    EXACT = "exact"            # same reference, amount and date
    FUZZY = "fuzzy"            # same reference, amount/date within tolerance
    AMOUNT_DATE = "amount_date"  # no usable reference; same amount, date in window


class ExceptionType(str, Enum):
    MISSING_IN_RIGHT = "missing_in_right"
    MISSING_IN_LEFT = "missing_in_left"
    AMOUNT_MISMATCH = "amount_mismatch"
    DUPLICATE = "duplicate"


@dataclass(frozen=True)
class Match:
    left: Transaction
    right: Transaction
    match_type: MatchType

    @property
    def amount_difference(self) -> Decimal:
        return self.left.amount - self.right.amount

    @property
    def day_difference(self) -> int:
        return abs((self.left.txn_date - self.right.txn_date).days)


@dataclass(frozen=True)
class ReconException:
    kind: ExceptionType
    transaction: Transaction
    detail: str
    counterpart: Transaction | None = None


@dataclass
class ReconResult:
    matches: list[Match] = field(default_factory=list)
    exceptions: list[ReconException] = field(default_factory=list)

    def exceptions_of(self, kind: ExceptionType) -> list[ReconException]:
        return [e for e in self.exceptions if e.kind is kind]

    def matches_of(self, kind: MatchType) -> list[Match]:
        return [m for m in self.matches if m.match_type is kind]

    @property
    def is_fully_reconciled(self) -> bool:
        return not self.exceptions
