import csv
import json
from datetime import date
from decimal import Decimal

from recon_engine.matcher import MatchConfig, reconcile
from recon_engine.models import Transaction
from recon_engine.report import format_summary, summarize, summary_json, write_exceptions_csv


def txn(txn_id, ref, amount, source):
    return Transaction(txn_id, ref, Decimal(amount), date(2026, 3, 1), source)


LEFT = [
    txn("B1", "A1", "100.00", "bank"),
    txn("B2", "A2", "40.00", "bank"),
    txn("B3", "A3", "70.00", "bank"),
]
RIGHT = [
    txn("S1", "A1", "100.00", "switch"),
    txn("S2", "A2", "55.00", "switch"),
    txn("S4", "Z4", "12.50", "switch"),
]


def run():
    result = reconcile(LEFT, RIGHT, MatchConfig(amount_tolerance=Decimal("1")))
    return result, summarize(result, len(LEFT), len(RIGHT))


def test_summary_counts_and_values():
    _, summary = run()

    assert summary.matched == 1
    assert summary.by_match_type == {"exact": 1}
    assert summary.by_exception_type == {
        "amount_mismatch": 1,
        "missing_in_right": 1,
        "missing_in_left": 1,
    }
    assert summary.unmatched_left_value == Decimal("70.00")
    assert summary.unmatched_right_value == Decimal("12.50")
    assert summary.net_mismatch_value == Decimal("-15.00")
    assert round(summary.match_rate, 3) == 0.333


def test_format_and_json_outputs():
    _, summary = run()

    text = format_summary(summary)
    assert "Matched           : 1 (33.3% of left)" in text
    assert "amount_mismatch" in text

    data = json.loads(summary_json(summary))
    assert data["net_mismatch_value"] == "-15.00"


def test_empty_inputs_count_as_reconciled():
    summary = summarize(reconcile([], []), 0, 0)
    assert summary.match_rate == 1.0
    assert "fully reconciled" in format_summary(summary)


def test_write_exceptions_csv(tmp_path):
    result, _ = run()
    out = tmp_path / "out" / "exceptions.csv"

    count = write_exceptions_csv(result, out)

    rows = list(csv.DictReader(out.open()))
    assert count == len(rows) == 3
    mismatch = next(r for r in rows if r["exception_type"] == "amount_mismatch")
    assert mismatch["counterpart_txn_id"] == "S2"
    assert mismatch["counterpart_amount"] == "55.00"
