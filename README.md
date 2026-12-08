# Open Treasury Toolkit

A small, transparent Python toolkit for comparing bank statement transactions with an internal ledger.

## Current functionality

- Read bank and ledger CSV files.
- Match transactions using transaction reference and amount.
- Identify unmatched bank and ledger entries.
- Export a reconciliation report to CSV.

This is an early-stage educational project. It is not accounting, audit, or regulatory software. Review results before using them in any operational process.

## Requirements

- Python 3.10+
- pandas

## Installation

```bash
python -m pip install -r requirements.txt
```

## CSV format

Both input files must contain these columns:

- `date`: transaction date (for example `2026-12-01`)
- `reference`: transaction reference
- `description`: transaction description
- `amount`: signed amount, using a decimal point (for example `125.50` or `-20.00`)

Example files are provided in `examples/`.

## Run

```bash
python -m treasury_toolkit reconcile examples/bank_statement.csv examples/internal_ledger.csv --output reconciliation_report.csv
```

The output contains one row per bank transaction and ledger transaction, with a status of `matched`, `bank_only`, or `ledger_only`.

## Matching logic

The initial version matches on a normalised reference and amount rounded to two decimal places. It does not yet perform fuzzy matching, date tolerances, currency conversion, or duplicate resolution. Transactions with repeated identical references and amounts are matched one-to-one in file order.

## Development and tests

```bash
python -m pip install -r requirements-dev.txt
pytest
```

Contributions, bug reports and suggestions are welcome. Please do not upload real customer, account, payment, or other confidential financial data to this repository.
