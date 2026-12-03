# recon-engine

[![CI](https://github.com/ramajaffer16/recon-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/ramajaffer16/recon-engine/actions/workflows/ci.yml)

A fast, rule-based engine for reconciling two financial transaction files,
for example a **bank statement** against a **payment switch / mobile money report**.

Reconciliation teams often do this by hand in spreadsheets: VLOOKUPs, eyeballing
amounts and chasing references that are formatted differently on each side.
`recon-engine` automates that work. It normalises messy input, matches
transactions in passes from strictest to loosest, and produces an exception
work-queue covering only what a person actually needs to look at.

> All data in this repository is synthetic. No real bank or customer data is used.

## Features

- **CSV and JSON input** with flexible column aliases (`id` / `transaction_id`, `amount` / `amt`, `rrn` / `reference`, …)
- **Normalisation**: strips reference prefixes, separators and zero-padding; parses `KES 1,500.00`,
  `(200.00)` and six date layouts; uses `Decimal` throughout, never floats for money
- **Row-level validation**: bad rows are reported with line numbers and never abort the run
- **Multi-pass matching**
  1. *Duplicates*: the same `txn_id` twice on one side is flagged
  2. *Exact*: same reference + amount + date
  3. *Fuzzy*: same reference, amount/date within configurable tolerance (settlement drift, FX rounding)
  4. *Amount + date*: for rows with no reference (e.g. agent cash deposits)
- **Amount mismatches reported as linked pairs**, not as two unrelated "missing" rows
- **Exception CSV** ready to use as an operations work-queue, plus text or JSON summaries
- **Scheduler-friendly exit codes**: `0` reconciled, `1` exceptions, `2` bad input

## Quick start

```bash
pip install -e ".[dev]"

recon-engine examples/bank_statement.csv examples/switch_report.json \
    --amount-tolerance 0.50 --date-window 1 \
    --exceptions-out reports/exceptions.csv
```

```text
Reconciliation summary
======================
Left transactions : 9
Right transactions: 8
Matched           : 6 (66.7% of left)
  - amount_date : 1
  - exact       : 4
  - fuzzy       : 1
Exceptions:
  - amount_mismatch : 1
  - duplicate       : 1
  - missing_in_left : 1
  - missing_in_right: 1
Unmatched value (left only) : 2200.00
Unmatched value (right only): 640.00
Net amount mismatch         : -90.00
```

Use `--json` for machine-readable output and `--no-fuzzy` for exact-only matching.

### As a library

```python
from decimal import Decimal
from recon_engine.loaders import load_file
from recon_engine.matcher import MatchConfig, reconcile

bank = load_file("bank.csv").transactions
switch = load_file("switch.json").transactions
result = reconcile(bank, switch, MatchConfig(amount_tolerance=Decimal("0.5"), date_window_days=1))

for exc in result.exceptions:
    print(exc.kind.value, exc.transaction.txn_id, exc.detail)
```

## Design

```
src/recon_engine/
├── models.py      # Transaction, Match, ReconException, ReconResult
├── normalize.py   # reference / amount / date normalisation
├── loaders.py     # CSV + JSON loading, column aliasing, row validation
├── matcher.py     # multi-pass matching pipeline
├── report.py      # summaries and exception CSV export
└── cli.py         # command-line entry point
```

**Why passes?** A transaction should always be claimed by the most confident rule
that fits it. Running exact matching first stops a loose rule from "stealing" a
transaction that has a perfect counterpart elsewhere in the file
(see `test_exact_pass_wins_over_fuzzy`).

**Performance.** A naive reconciliation compares every left row with every right
row: O(n·m). Each pass here builds a hash index over the right side, keyed on
`(reference, amount, date)`, on reference, or on amount, so lookups are O(1) on
average and a full run is roughly linear.

```bash
python benchmarks/bench_matcher.py --size 20000
```

```text
rows: 20000 left / 19601 right
indexed matcher : 0.112s  (18996 matches, 1004 exceptions)
naive (projected from 3000): 10.676s  (exact pass only)
speed-up        : ~96x
```

The gap widens as files grow, because the naive approach is quadratic.

## Testing

```bash
pytest --cov=recon_engine
```

CI runs the test suite on Python 3.10–3.13, smoke-tests the CLI on the example
data and runs the benchmark on every push.

## Roadmap

- Many-to-one matching (one bulk settlement against many individual payments)
- Configurable rules from YAML
- Streaming loader for very large files

## License

MIT
