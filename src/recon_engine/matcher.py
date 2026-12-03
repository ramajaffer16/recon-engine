"""Matching engine.

The naive approach compares every left transaction with every right one,
which is O(n*m) and too slow for daily files with hundreds of thousands of
rows. Instead the right side is indexed in a hash map keyed on
(reference, amount, date), so each left transaction is matched in O(1)
on average and the whole pass is O(n + m).
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Sequence

from .models import ExceptionType, Match, MatchType, ReconException, ReconResult, Transaction


def _exact_key(txn: Transaction) -> tuple:
    return (txn.reference, txn.amount, txn.txn_date)


def reconcile(left: Sequence[Transaction], right: Sequence[Transaction]) -> ReconResult:
    """Reconcile two transaction lists using exact matching."""
    result = ReconResult()

    index: dict[tuple, deque[Transaction]] = defaultdict(deque)
    for txn in right:
        if txn.reference:
            index[_exact_key(txn)].append(txn)

    matched_right: set[int] = set()
    for txn in left:
        bucket = index.get(_exact_key(txn)) if txn.reference else None
        if bucket:
            other = bucket.popleft()
            matched_right.add(id(other))
            result.matches.append(Match(txn, other, MatchType.EXACT))
        else:
            result.exceptions.append(
                ReconException(ExceptionType.MISSING_IN_RIGHT, txn, "no matching transaction in right file")
            )

    for txn in right:
        if id(txn) not in matched_right:
            result.exceptions.append(
                ReconException(ExceptionType.MISSING_IN_LEFT, txn, "no matching transaction in left file")
            )
    return result
