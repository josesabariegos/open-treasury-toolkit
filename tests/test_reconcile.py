
import pandas as pd
import pytest

from treasury_toolkit.reconcile import reconcile, load_transactions


def test_reconcile_matches_and_identifies_unmatched_rows():
    bank = pd.DataFrame([
        {"date": "2026-12-01", "reference": "REF001", "description": "Incoming payment", "amount": 100.00},
        {"date": "2026-12-02", "reference": "REF002", "description": "Bank fee", "amount": -5.00},
    ])
    ledger = pd.DataFrame([
        {"date": "2026-12-01", "reference": "REF001", "description": "Customer payment", "amount": 100.00},
        {"date": "2026-12-03", "reference": "REF003", "description": "Supplier payment", "amount": -40.00},
    ])

    result = reconcile(bank, ledger)

    assert result["status"].tolist() == [
        "matched", "bank_only", "ledger_only"
    ]


def test_reference_normalisation(tmp_path):
    csv_file = tmp_path / "transactions.csv"

    pd.DataFrame([
        {"date": "2026-12-01", "reference": " ref001 ",
         "description": "Payment", "amount": "100.00"}
    ]).to_csv(csv_file, index=False)

    result = load_transactions(csv_file, "bank")

    assert result.iloc[0]["reference"] == "REF001"
    assert result.iloc[0]["amount"] == 100.00


def test_missing_columns_are_rejected(tmp_path):
    csv_file = tmp_path / "invalid.csv"

    pd.DataFrame([
        {"date": "2026-12-01", "reference": "REF001"}
    ]).to_csv(csv_file, index=False)

    with pytest.raises(ValueError, match="missing required columns"):
        load_transactions(csv_file, "bank")


def test_invalid_amount_is_rejected(tmp_path):
    csv_file = tmp_path / "invalid_amount.csv"

    pd.DataFrame([
        {"date": "2026-12-01", "reference": "REF001",
         "description": "Payment", "amount": "not-a-number"}
    ]).to_csv(csv_file, index=False)

    with pytest.raises(ValueError):
        load_transactions(csv_file, "bank")


def test_duplicate_references_are_matched_one_to_one():
    bank = pd.DataFrame([
        {"date": "2026-12-01", "reference": "REF001",
         "description": "Payment 1", "amount": 100.00},
        {"date": "2026-12-02", "reference": "REF001",
         "description": "Payment 2", "amount": 100.00},
    ])

    ledger = pd.DataFrame([
        {"date": "2026-12-01", "reference": "REF001",
         "description": "Ledger payment", "amount": 100.00},
    ])

    result = reconcile(bank, ledger)

    assert result["status"].tolist() == ["matched", "bank_only"]
