
"""CSV-based bank-to-ledger reconciliation with cautious matching."""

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
        raise ValueError(
            f"{source} CSV is missing required columns: "
            f"{', '.join(sorted(missing))}"
        )

    frame = frame.copy()
    frame["reference"] = (
        frame["reference"].fillna("").astype(str).str.strip().str.upper()
    )
    frame["amount"] = pd.to_numeric(
        frame["amount"], errors="raise"
    ).round(2)
    frame["date"] = frame["date"].astype(str)
    frame["description"] = frame["description"].fillna("").astype(str)
    frame["_source"] = source

    return frame


def find_potential_duplicates(
    bank: pd.DataFrame,
    ledger: pd.DataFrame,
) -> pd.DataFrame:
    """Identify possible duplicate transactions within each source."""

    duplicate_groups = []

    for source, transactions in [
        ("bank", bank),
        ("ledger", ledger),
    ]:
        duplicates = transactions.copy()

        duplicates["reference"] = (
            duplicates["reference"]
            .fillna("")
            .astype(str)
            .str.strip()
            .str.upper()
        )

        # Do not flag transactions without a reference.
        duplicates = duplicates[duplicates["reference"] != ""]

        grouped = (
            duplicates
            .groupby(["date", "reference", "amount"], dropna=False)
            .agg(
                duplicate_count=("reference", "size"),
                descriptions=("description", lambda values: " | ".join(values.astype(str))),
            )
            .reset_index()
        )

        grouped = grouped[grouped["duplicate_count"] > 1]

        if not grouped.empty:
            grouped.insert(0, "source", source)
            duplicate_groups.append(grouped)

    columns = [
        "source",
        "date",
        "reference",
        "amount",
        "duplicate_count",
        "descriptions",
    ]

    if not duplicate_groups:
        return pd.DataFrame(columns=columns)

    return pd.concat(duplicate_groups, ignore_index=True)[columns]


def find_amount_mismatches(
    bank: pd.DataFrame,
    ledger: pd.DataFrame,
    max_date_difference_days: int = 3,
) -> pd.DataFrame:
    """Identify unique possible matches with different transaction amounts."""

    if max_date_difference_days < 0:
        raise ValueError("Date tolerance cannot be negative.")

    bank = bank.reset_index(drop=True).copy()
    ledger = ledger.reset_index(drop=True).copy()

    bank_dates = pd.to_datetime(bank["date"], errors="coerce")
    ledger_dates = pd.to_datetime(ledger["date"], errors="coerce")

    bank_candidates = defaultdict(list)
    ledger_candidates = defaultdict(list)

    for bank_idx, bank_row in bank.iterrows():
        bank_reference = str(bank_row["reference"]).strip().upper()

        if not bank_reference:
            continue

        bank_date = bank_dates.iloc[bank_idx]

        if pd.isna(bank_date):
            continue

        for ledger_idx, ledger_row in ledger.iterrows():
            ledger_reference = str(ledger_row["reference"]).strip().upper()

            if ledger_reference != bank_reference:
                continue

            ledger_date = ledger_dates.iloc[ledger_idx]

            if pd.isna(ledger_date):
                continue

            date_difference = abs((bank_date - ledger_date).days)

            bank_amount = round(float(bank_row["amount"]), 2)
            ledger_amount = round(float(ledger_row["amount"]), 2)

            if (
                date_difference <= max_date_difference_days
                and bank_amount != ledger_amount
            ):
                bank_candidates[bank_idx].append(ledger_idx)
                ledger_candidates[ledger_idx].append(bank_idx)

    rows = []

    for bank_idx, candidates in bank_candidates.items():
        if len(candidates) != 1:
            continue

        ledger_idx = candidates[0]

        if len(ledger_candidates[ledger_idx]) != 1:
            continue

        bank_row = bank.iloc[bank_idx]
        ledger_row = ledger.iloc[ledger_idx]

        bank_amount = round(float(bank_row["amount"]), 2)
        ledger_amount = round(float(ledger_row["amount"]), 2)

        rows.append({
            "status": "amount_mismatch",
            "bank_date": bank_row["date"],
            "bank_reference": bank_row["reference"],
            "bank_description": bank_row["description"],
            "bank_amount": bank_amount,
            "ledger_date": ledger_row["date"],
            "ledger_reference": ledger_row["reference"],
            "ledger_description": ledger_row["description"],
            "ledger_amount": ledger_amount,
            "amount_difference": round(bank_amount - ledger_amount, 2),
            "absolute_difference": round(abs(bank_amount - ledger_amount), 2),
        })

    return pd.DataFrame(rows)

def reconcile(
    bank: pd.DataFrame,
    ledger: pd.DataFrame,
    max_date_difference_days: int = 3,
) -> pd.DataFrame:
    """
    Match transactions in two stages.

    Stage 1: Exact reference and amount.
    Stage 2: Same amount and date within the allowed tolerance.

    Stage 2 matches are only accepted when the candidate is unique
    from both the bank and ledger perspectives.
    """
    if max_date_difference_days < 0:
        raise ValueError("Date tolerance cannot be negative.")

    bank = bank.reset_index(drop=True).copy()
    ledger = ledger.reset_index(drop=True).copy()

    ledger_queues = defaultdict(deque)

    for idx, row in ledger.iterrows():
        key = (str(row["reference"]).strip().upper(),
               round(float(row["amount"]), 2))
        if key[0]:
            ledger_queues[key].append(idx)

    matches = {}
    ledger_used = set()

    # Stage 1: Exact reference and amount matching.
    for bank_idx, bank_row in bank.iterrows():
        key = (
            str(bank_row["reference"]).strip().upper(),
            round(float(bank_row["amount"]), 2),
        )

        if key[0] and ledger_queues[key]:
            ledger_idx = ledger_queues[key].popleft()
            matches[bank_idx] = (ledger_idx, "exact_reference")
            ledger_used.add(ledger_idx)

    # Stage 2: Amount and date matching for remaining transactions.
    bank_dates = pd.to_datetime(bank["date"], errors="coerce")
    ledger_dates = pd.to_datetime(ledger["date"], errors="coerce")

    remaining_bank = [
        i for i in bank.index if i not in matches
    ]
    remaining_ledger = [
        i for i in ledger.index if i not in ledger_used
    ]

    bank_candidates = defaultdict(list)
    ledger_candidates = defaultdict(list)

    for bank_idx in remaining_bank:
        bank_amount = round(float(bank.iloc[bank_idx]["amount"]), 2)
        bank_date = bank_dates.iloc[bank_idx]

        if pd.isna(bank_date):
            continue

        for ledger_idx in remaining_ledger:
            ledger_amount = round(
                float(ledger.iloc[ledger_idx]["amount"]), 2
            )
            ledger_date = ledger_dates.iloc[ledger_idx]

            if pd.isna(ledger_date):
                continue

            date_difference = abs((bank_date - ledger_date).days)

            if (
                bank_amount == ledger_amount
                and date_difference <= max_date_difference_days
            ):
                bank_candidates[bank_idx].append(ledger_idx)
                ledger_candidates[ledger_idx].append(bank_idx)

    # Accept only unique, mutually unambiguous candidates.
    for bank_idx in remaining_bank:
        candidates = bank_candidates[bank_idx]

        if len(candidates) != 1:
            continue

        ledger_idx = candidates[0]

        if (
            len(ledger_candidates[ledger_idx]) == 1
            and ledger_idx not in ledger_used
        ):
            matches[bank_idx] = (ledger_idx, "amount_and_date")
            ledger_used.add(ledger_idx)

    # Build the reconciliation report.
    rows = []

    for bank_idx, bank_row in bank.iterrows():
        if bank_idx in matches:
            ledger_idx, method = matches[bank_idx]
            ledger_row = ledger.iloc[ledger_idx]
            status = (
                "matched"
                if method == "exact_reference"
                else "probable_match"
            )
        else:
            ledger_row = None
            method = ""
            status = "bank_only"

        rows.append({
            "status": status,
            "match_method": method,
            "bank_date": bank_row["date"],
            "bank_reference": bank_row["reference"],
            "bank_description": bank_row["description"],
            "bank_amount": bank_row["amount"],
            "ledger_date": ledger_row["date"] if ledger_row is not None else "",
            "ledger_reference": ledger_row["reference"] if ledger_row is not None else "",
            "ledger_description": ledger_row["description"] if ledger_row is not None else "",
            "ledger_amount": ledger_row["amount"] if ledger_row is not None else "",
        })

    for ledger_idx, ledger_row in ledger.iterrows():
        if ledger_idx not in ledger_used:
            rows.append({
                "status": "ledger_only",
                "match_method": "",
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
    parser = argparse.ArgumentParser(
        description="Reconcile bank statement and internal ledger CSV files."
    )
    parser.add_argument("bank_csv", help="Path to bank statement CSV")
    parser.add_argument("ledger_csv", help="Path to internal ledger CSV")
    parser.add_argument(
        "--output",
        default="reconciliation_report.csv",
        help="Output CSV path",
    )
    parser.add_argument(
        "--date-tolerance",
        type=int,
        default=3,
        help="Maximum date difference in days for probable matches",
    )

    args = parser.parse_args()

    bank = load_transactions(args.bank_csv, "bank")
    ledger = load_transactions(args.ledger_csv, "ledger")

    report = reconcile(
        bank,
        ledger,
        max_date_difference_days=args.date_tolerance,
    )

    report.to_csv(args.output, index=False)

    counts = report["status"].value_counts().to_dict()

    print(f"Reconciliation report saved to {args.output}")
    print(f"Exact matches: {counts.get('matched', 0)}")
    print(f"Probable matches: {counts.get('probable_match', 0)}")
    print(f"Bank only: {counts.get('bank_only', 0)}")
    print(f"Ledger only: {counts.get('ledger_only', 0)}")


if __name__ == "__main__":
    main()
