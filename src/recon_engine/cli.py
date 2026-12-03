"""Command-line interface.

Exit codes are designed for schedulers and CI jobs:
  0  fully reconciled
  1  reconciliation completed with exceptions
  2  input could not be processed
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal, InvalidOperation
from typing import Sequence

from . import __version__
from .loaders import SchemaError, load_file
from .matcher import MatchConfig, reconcile
from .report import format_summary, summarize, summary_json, write_exceptions_csv

EXIT_OK, EXIT_EXCEPTIONS, EXIT_INPUT_ERROR = 0, 1, 2


def _decimal(value: str) -> Decimal:
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be >= 0")
    return parsed


def _non_negative_int(value: str) -> int:
    parsed = int(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be >= 0")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="recon-engine",
        description="Reconcile two transaction files (CSV or JSON).",
    )
    parser.add_argument("left", help="left file, e.g. the bank statement")
    parser.add_argument("right", help="right file, e.g. the payment switch report")
    parser.add_argument("--amount-tolerance", type=_decimal, default=Decimal("0"),
                        help="max absolute amount difference for a fuzzy match (default 0)")
    parser.add_argument("--date-window", type=_non_negative_int, default=0,
                        help="max days between dates for a fuzzy match (default 0)")
    parser.add_argument("--no-fuzzy", action="store_true", help="only perform exact matching")
    parser.add_argument("--exceptions-out", metavar="PATH", help="write exceptions to this CSV file")
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        left = load_file(args.left)
        right = load_file(args.right)
    except (OSError, SchemaError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    for name, loaded in (("left", left), ("right", right)):
        for err in loaded.errors:
            print(f"warning: {name} line {err.line}: {err.message}", file=sys.stderr)

    config = MatchConfig(
        amount_tolerance=args.amount_tolerance,
        date_window_days=args.date_window,
        fuzzy=not args.no_fuzzy,
    )
    result = reconcile(left.transactions, right.transactions, config)
    summary = summarize(result, len(left.transactions), len(right.transactions))

    print(summary_json(summary) if args.json else format_summary(summary))
    if args.exceptions_out:
        count = write_exceptions_csv(result, args.exceptions_out)
        print(f"Wrote {count} exception(s) to {args.exceptions_out}", file=sys.stderr)

    return EXIT_OK if result.is_fully_reconciled else EXIT_EXCEPTIONS


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
