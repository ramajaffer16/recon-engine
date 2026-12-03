"""Matching engine.

Reconciliation runs as a pipeline of passes, from strictest to loosest, so a
transaction is always claimed by the most confident rule that fits it:

0. **Duplicates**: a txn_id seen twice on the same side is flagged, and only
   the first copy is matched.
1. **Exact**: same reference, amount and date.
2. **Fuzzy reference**: same reference, with amount and date inside the
   configured tolerance. A reference hit whose amount is *outside*
   tolerance is reported as an ``AMOUNT_MISMATCH`` pair, not as two
   unrelated missing records, which is what an operator actually needs to
   investigate.
3. **Amount + date**: one side has no usable reference (common with cash
   and agent deposits), so pair on exact amount and nearest date.

The naive approach compares every left row with every right row, which is
O(n*m). Every pass here is driven by a hash index on the right side, so a
full run is roughly O(n + m) plus the small candidate lists inside each
bucket.
"""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from decimal import Decimal
from typing import Sequence

from .models import ExceptionType, Match, MatchType, ReconException, ReconResult, Transaction


@dataclass(frozen=True)
class MatchConfig:
    amount_tolerance: Decimal = Decimal("0.00")
    date_window_days: int = 0
    fuzzy: bool = True

    def __post_init__(self) -> None:
        if self.amount_tolerance < 0:
            raise ValueError("amount_tolerance must be >= 0")
        if self.date_window_days < 0:
            raise ValueError("date_window_days must be >= 0")


def _exact_key(txn: Transaction) -> tuple:
    return (txn.reference, txn.amount, txn.txn_date)


def _split_duplicates(txns: Sequence[Transaction], result: ReconResult) -> list[Transaction]:
    seen: dict[str, Transaction] = {}
    unique: list[Transaction] = []
    for txn in txns:
        first = seen.get(txn.txn_id)
        if first is not None:
            result.exceptions.append(
                ReconException(
                    ExceptionType.DUPLICATE,
                    txn,
                    f"duplicate txn_id {txn.txn_id!r} in {txn.source}",
                    counterpart=first,
                )
            )
            continue
        seen[txn.txn_id] = txn
        unique.append(txn)
    return unique


class _Matcher:
    """Holds the state of one reconciliation run."""

    def __init__(self, left: list[Transaction], right: list[Transaction], config: MatchConfig, result: ReconResult):
        self.left = left
        self.right = right
        self.config = config
        self.result = result
        self.left_done: set[int] = set()
        self.right_done: set[int] = set()

    def _pair(self, li: int, ri: int, kind: MatchType) -> None:
        self.left_done.add(li)
        self.right_done.add(ri)
        self.result.matches.append(Match(self.left[li], self.right[ri], kind))

    def _open_left(self):
        return ((i, t) for i, t in enumerate(self.left) if i not in self.left_done)

    def exact_pass(self) -> None:
        index: dict[tuple, deque[int]] = defaultdict(deque)
        for ri, txn in enumerate(self.right):
            if txn.reference:
                index[_exact_key(txn)].append(ri)
        for li, txn in self._open_left():
            if not txn.reference:
                continue
            bucket = index.get(_exact_key(txn))
            if bucket:
                self._pair(li, bucket.popleft(), MatchType.EXACT)

    def reference_pass(self) -> None:
        by_ref: dict[str, list[int]] = defaultdict(list)
        for ri, txn in enumerate(self.right):
            if ri not in self.right_done and txn.reference:
                by_ref[txn.reference].append(ri)

        tol, window = self.config.amount_tolerance, self.config.date_window_days
        for li, txn in self._open_left():
            candidates = [ri for ri in by_ref.get(txn.reference, ()) if ri not in self.right_done]
            if not txn.reference or not candidates:
                continue

            def distance(ri: int) -> tuple:
                other = self.right[ri]
                return (abs(txn.amount - other.amount), abs((txn.txn_date - other.txn_date).days), ri)

            ranked = sorted(candidates, key=distance)
            within = [ri for ri in ranked if distance(ri)[0] <= tol and distance(ri)[1] <= window]
            if within:
                self._pair(li, within[0], MatchType.FUZZY)
                continue

            # Same reference but amount outside tolerance: report as a linked pair.
            dated = [ri for ri in ranked if distance(ri)[1] <= window]
            if dated:
                ri = dated[0]
                other = self.right[ri]
                self.left_done.add(li)
                self.right_done.add(ri)
                self.result.exceptions.append(
                    ReconException(
                        ExceptionType.AMOUNT_MISMATCH,
                        txn,
                        f"reference {txn.reference} amount {txn.amount} vs {other.amount} "
                        f"(difference {txn.amount - other.amount})",
                        counterpart=other,
                    )
                )

    def amount_date_pass(self) -> None:
        by_amount: dict[Decimal, list[int]] = defaultdict(list)
        for ri, txn in enumerate(self.right):
            if ri not in self.right_done:
                by_amount[txn.amount].append(ri)

        window = self.config.date_window_days
        for li, txn in self._open_left():
            best: tuple[int, int] | None = None
            for ri in by_amount.get(txn.amount, ()):
                if ri in self.right_done:
                    continue
                other = self.right[ri]
                if txn.reference and other.reference:
                    continue  # both have references that disagree: not safe to pair
                days = abs((txn.txn_date - other.txn_date).days)
                if days <= window and (best is None or days < best[0]):
                    best = (days, ri)
            if best is not None:
                self._pair(li, best[1], MatchType.AMOUNT_DATE)

    def report_unmatched(self) -> None:
        for li, txn in self._open_left():
            self.result.exceptions.append(
                ReconException(ExceptionType.MISSING_IN_RIGHT, txn, "no matching transaction in right file")
            )
        for ri, txn in enumerate(self.right):
            if ri not in self.right_done:
                self.result.exceptions.append(
                    ReconException(ExceptionType.MISSING_IN_LEFT, txn, "no matching transaction in left file")
                )


def reconcile(
    left: Sequence[Transaction],
    right: Sequence[Transaction],
    config: MatchConfig | None = None,
) -> ReconResult:
    """Reconcile two transaction lists and return matches plus exceptions."""
    config = config or MatchConfig()
    result = ReconResult()
    matcher = _Matcher(_split_duplicates(left, result), _split_duplicates(right, result), config, result)

    matcher.exact_pass()
    if config.fuzzy:
        matcher.reference_pass()
        matcher.amount_date_pass()
    matcher.report_unmatched()
    return result
