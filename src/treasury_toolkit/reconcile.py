"""Simple CSV-based bank-to-ledger reconciliation."""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
from pathlib import Path

import pandas as pd

REQUIRED_COLUMNS = {"date", "reference", "description", "amount"}


def load_transactions(path: str | Path, source: str) -> pd.DataFrame:
    """Load and validate a transaction CSV."""
    frame = pd.read_csv(path, dtype={"reference": "string"})
    missing = REQUIRED_COLUMNS.difference(frame.columns)
    if missing:
        raise ValueError(f"{source} CSV is missing required columns: {', '.join(sorted(missing))}")

    frame = frame.copy()
    frame["reference"] = frame["reference"].fillna("").astype(str).str.strip().str.upper()
    frame["amount"] = pd.to_numeric(frame["amount"], errors="raise").round(2)
    frame["date"] = frame["date"].astype(str)
    frame["description"] = frame["description"].fillna("").astype(str)
    frame["_source"] = source
    return frame


def reconcile(bank: pd.DataFrame, ledger: pd.DataFrame) -> pd.DataFrame:
    """Match one-to-one on normalised reference and amount."""
    ledger_queues: dict[tuple[str, float], deque[int]] = defaultdict(deque)

    for idx, row in ledger.reset_index(drop=True).iterrows():
        key = (row["reference"], round(float(row["amount"]), 2))
        ledger_queues[key].append(idx)

    ledger_used: set[int] = set()
    rows: list[dict] = []

    bank = bank.reset_index(drop=True)
    ledger = ledger.reset_index(drop=True)

    for _, bank_row in bank.iterrows():
        key = (bank_row["reference"], round(float(bank_row["amount"]), 2))
        queue = ledger_queues.get(key)

        if queue:
            ledger_idx = queue.popleft()
            ledger_used.add(ledger_idx)
            ledger_row = ledger.iloc[ledger_idx]
            rows.append({
                "status": "matched",
                "bank_date": bank_row["date"],
                "bank_reference": bank_row["reference"],
                "bank_description": bank_row["description"],
                "bank_amount": bank_row["amount"],
                "ledger_date": ledger_row["date"],
                "ledger_reference": ledger_row["reference"],
                "ledger_description": ledger_row["description"],
                "ledger_amount": ledger_row["amount"],
            })
        else:
            rows.append({
                "status": "bank_only",
                "bank_date": bank_row["date"],
                "bank_reference": bank_row["reference"],
                "bank_description": bank_row["description"],
                "bank_amount": bank_row["amount"],
                "ledger_date": "",
                "ledger_reference": "",
                "ledger_description": "",
                "ledger_amount": "",
            })

    for ledger_idx, ledger_row in ledger.iterrows():
        if ledger_idx not in ledger_used:
            rows.append({
                "status": "ledger_only",
                "bank_date": "",
                "bank_reference": "",
                "bank_description": "",
                "bank_amount": "",
                "ledger_date": ledger_row["date"],
                "ledger_reference": ledger_row["reference"],
                "ledger_description": ledger_row["description"],
                "ledger_amount": ledger_row["amount"],
            })

    return pd.DataFrame(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Reconcile bank statement and internal ledger CSV files.")
    parser.add_argument("bank_csv", help="Path to bank statement CSV")
    parser.add_argument("ledger_csv", help="Path to internal ledger CSV")
    parser.add_argument("--output", default="reconciliation_report.csv", help="Output CSV path")
    args = parser.parse_args()

    bank = load_transactions(args.bank_csv, "bank")
    ledger = load_transactions(args.ledger_csv, "ledger")
    report = reconcile(bank, ledger)
    report.to_csv(args.output, index=False)

    counts = report["status"].value_counts().to_dict()
    print(f"Reconciliation report saved to {args.output}")
    print(f"Matched: {counts.get('matched', 0)}")
    print(f"Bank only: {counts.get('bank_only', 0)}")
    print(f"Ledger only: {counts.get('ledger_only', 0)}")


if __name__ == "__main__":
    main()
