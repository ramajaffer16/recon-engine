from datetime import date
from decimal import Decimal

import pytest

from recon_engine.matcher import MatchConfig, reconcile
from recon_engine.models import ExceptionType, MatchType, Transaction


def txn(txn_id, ref, amount, day=1, source="bank"):
    return Transaction(txn_id, ref, Decimal(amount), date(2026, 3, day), source)


def ids(items):
    return [e.transaction.txn_id for e in items]


LOOSE = MatchConfig(amount_tolerance=Decimal("1.00"), date_window_days=2)


def test_exact_matches_and_missing_on_both_sides():
    left = [txn("B1", "A1", "100.00"), txn("B2", "A2", "50.00")]
    right = [txn("S1", "A1", "100.00", source="switch"), txn("S9", "Z9", "5.00", source="switch")]

    result = reconcile(left, right)

    assert [(m.left.txn_id, m.right.txn_id) for m in result.matches] == [("B1", "S1")]
    assert result.matches[0].match_type is MatchType.EXACT
    assert ids(result.exceptions_of(ExceptionType.MISSING_IN_RIGHT)) == ["B2"]
    assert ids(result.exceptions_of(ExceptionType.MISSING_IN_LEFT)) == ["S9"]


def test_each_right_transaction_is_used_once():
    left = [txn("B1", "A1", "10.00"), txn("B2", "A1", "10.00")]
    right = [txn("S1", "A1", "10.00", source="switch")]

    result = reconcile(left, right)

    assert len(result.matches) == 1
    assert len(result.exceptions_of(ExceptionType.MISSING_IN_RIGHT)) == 1


def test_fuzzy_match_within_tolerance_and_window():
    left = [txn("B1", "A1", "100.00", day=1)]
    right = [txn("S1", "A1", "100.50", day=3, source="switch")]

    result = reconcile(left, right, LOOSE)

    assert result.is_fully_reconciled
    match = result.matches[0]
    assert match.match_type is MatchType.FUZZY
    assert match.amount_difference == Decimal("-0.50")
    assert match.day_difference == 2


def test_fuzzy_picks_closest_candidate():
    left = [txn("B1", "A1", "100.00", day=2)]
    right = [
        txn("S1", "A1", "100.90", day=2, source="switch"),
        txn("S2", "A1", "100.10", day=3, source="switch"),
    ]

    result = reconcile(left, right, LOOSE)

    assert result.matches[0].right.txn_id == "S2"
    assert ids(result.exceptions_of(ExceptionType.MISSING_IN_LEFT)) == ["S1"]


def test_exact_pass_wins_over_fuzzy():
    left = [txn("B1", "A1", "100.00", day=1), txn("B2", "A1", "100.40", day=1)]
    right = [
        txn("S1", "A1", "100.40", day=1, source="switch"),
        txn("S2", "A1", "100.00", day=1, source="switch"),
    ]

    result = reconcile(left, right, LOOSE)

    pairs = {(m.left.txn_id, m.right.txn_id, m.match_type) for m in result.matches}
    assert pairs == {("B1", "S2", MatchType.EXACT), ("B2", "S1", MatchType.EXACT)}


def test_amount_mismatch_is_reported_as_pair():
    left = [txn("B1", "A1", "100.00")]
    right = [txn("S1", "A1", "150.00", source="switch")]

    result = reconcile(left, right, LOOSE)

    (exc,) = result.exceptions
    assert exc.kind is ExceptionType.AMOUNT_MISMATCH
    assert exc.counterpart.txn_id == "S1"
    assert "-50.00" in exc.detail


def test_amount_date_match_when_reference_missing():
    left = [txn("B1", "", "2500.00", day=4)]
    right = [
        txn("S1", "X1", "2500.00", day=4, source="switch"),
        txn("S2", "X2", "2500.00", day=9, source="switch"),
    ]

    result = reconcile(left, right, LOOSE)

    assert result.matches[0].match_type is MatchType.AMOUNT_DATE
    assert result.matches[0].right.txn_id == "S1"


def test_amount_date_never_pairs_conflicting_references():
    left = [txn("B1", "A1", "10.00")]
    right = [txn("S1", "Z9", "10.00", source="switch")]

    result = reconcile(left, right, LOOSE)

    assert not result.matches
    assert len(result.exceptions) == 2


def test_fuzzy_can_be_disabled():
    left = [txn("B1", "A1", "100.00")]
    right = [txn("S1", "A1", "100.50", source="switch")]

    result = reconcile(left, right, MatchConfig(amount_tolerance=Decimal("1"), fuzzy=False))

    assert not result.matches


def test_duplicates_are_flagged_and_first_copy_matched():
    left = [txn("B1", "A1", "10.00"), txn("B1", "A1", "10.00")]
    right = [txn("S1", "A1", "10.00", source="switch")]

    result = reconcile(left, right)

    assert len(result.matches) == 1
    (dup,) = result.exceptions_of(ExceptionType.DUPLICATE)
    assert dup.counterpart is left[0]
    assert dup.transaction is left[1]


@pytest.mark.parametrize("kwargs", [{"amount_tolerance": Decimal("-1")}, {"date_window_days": -1}])
def test_config_validation(kwargs):
    with pytest.raises(ValueError):
        MatchConfig(**kwargs)
