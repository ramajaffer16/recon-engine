"""Benchmark the indexed matcher against a naive nested-loop matcher.

Usage:
    python benchmarks/bench_matcher.py --size 20000

The naive matcher is only run up to --naive-limit rows because it is
quadratic; past that its time is extrapolated from the measured run.
"""

from __future__ import annotations

import argparse
import random
import sys
import time
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from recon_engine.matcher import MatchConfig, reconcile  # noqa: E402
from recon_engine.models import Transaction  # noqa: E402


def generate(size: int, seed: int = 42) -> tuple[list[Transaction], list[Transaction]]:
    rng = random.Random(seed)
    start = date(2026, 1, 1)
    left, right = [], []
    for i in range(size):
        ref = f"{100000 + i}"
        amount = Decimal(rng.randint(100, 5_000_000)) / 100
        day = start + timedelta(days=rng.randint(0, 30))
        left.append(Transaction(f"L{i}", ref, amount, day, "bank"))

        roll = rng.random()
        if roll < 0.90:    # clean match
            right.append(Transaction(f"R{i}", ref, amount, day, "switch"))
        elif roll < 0.95:  # settlement drift
            right.append(Transaction(f"R{i}", ref, amount + Decimal("0.30"), day + timedelta(days=1), "switch"))
        elif roll < 0.98:  # wrong amount
            right.append(Transaction(f"R{i}", ref, amount * 2, day, "switch"))
        # else: missing on the right
    rng.shuffle(right)
    return left, right


def naive_exact(left: list[Transaction], right: list[Transaction]) -> int:
    used: set[int] = set()
    matched = 0
    for a in left:
        for j, b in enumerate(right):
            if j not in used and a.reference == b.reference and a.amount == b.amount and a.txn_date == b.txn_date:
                used.add(j)
                matched += 1
                break
    return matched


def timed(fn, *args):
    t0 = time.perf_counter()
    value = fn(*args)
    return value, time.perf_counter() - t0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=20_000)
    parser.add_argument("--naive-limit", type=int, default=3_000)
    args = parser.parse_args()

    left, right = generate(args.size)
    config = MatchConfig(amount_tolerance=Decimal("0.50"), date_window_days=1)
    result, fast = timed(reconcile, left, right, config)
    print(f"rows: {len(left)} left / {len(right)} right")
    print(f"indexed matcher : {fast:.3f}s  ({len(result.matches)} matches, {len(result.exceptions)} exceptions)")

    n = min(args.size, args.naive_limit)
    small_l, small_r = generate(n)
    _, slow = timed(naive_exact, small_l, small_r)
    projected = slow * (args.size / n) ** 2
    label = "naive (measured)" if n == args.size else f"naive (projected from {n})"
    print(f"{label}: {projected:.3f}s  (exact pass only)")
    print(f"speed-up        : ~{projected / fast:,.0f}x")


if __name__ == "__main__":
    main()
