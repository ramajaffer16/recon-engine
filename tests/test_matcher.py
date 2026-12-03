from datetime import date
from decimal import Decimal

from recon_engine.matcher import reconcile
from recon_engine.models import ExceptionType, MatchType, Transaction


def txn(txn_id, ref, amount, day=1, source="bank"):
    return Transaction(txn_id, ref, Decimal(amount), date(2026, 3, day), source)


def test_exact_matches_and_missing_on_both_sides():
    left = [txn("B1", "A1", "100.00"), txn("B2", "A2", "50.00")]
    right = [txn("S1", "A1", "100.00", source="switch"), txn("S9", "Z9", "5.00", source="switch")]

    result = reconcile(left, right)

    assert [(m.left.txn_id, m.right.txn_id) for m in result.matches] == [("B1", "S1")]
    assert result.matches[0].match_type is MatchType.EXACT
    assert [e.transaction.txn_id for e in result.exceptions_of(ExceptionType.MISSING_IN_RIGHT)] == ["B2"]
    assert [e.transaction.txn_id for e in result.exceptions_of(ExceptionType.MISSING_IN_LEFT)] == ["S9"]


def test_each_right_transaction_is_used_once():
    left = [txn("B1", "A1", "10.00"), txn("B2", "A1", "10.00")]
    right = [txn("S1", "A1", "10.00", source="switch")]

    result = reconcile(left, right)

    assert len(result.matches) == 1
    assert len(result.exceptions_of(ExceptionType.MISSING_IN_RIGHT)) == 1


def test_fully_reconciled():
    left = [txn("B1", "A1", "10.00")]
    right = [txn("S1", "A1", "10.00", source="switch")]
    assert reconcile(left, right).is_fully_reconciled
