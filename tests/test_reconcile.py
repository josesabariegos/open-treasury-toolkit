
import pandas as pd
import pytest

from treasury_toolkit.reconcile import load_transactions, reconcile


def test_exact_match_and_unmatched_rows():
    bank = pd.DataFrame([
        {"date": "2026-12-01", "reference": "REF1", "description": "Payment", "amount": 100.00},
        {"date": "2026-12-02", "reference": "REF2", "description": "Bank only", "amount": 50.00},
    ])
    ledger = pd.DataFrame([
        {"date": "2026-12-01", "reference": "REF1", "description": "Payment", "amount": 100.00},
        {"date": "2026-12-03", "reference": "REF3", "description": "Ledger only", "amount": 75.00},
    ])

    result = reconcile(bank, ledger)

    assert result["status"].tolist() == ["matched", "bank_only", "ledger_only"]


def test_reference_normalisation(tmp_path):
    csv_file = tmp_path / "transactions.csv"
    csv_file.write_text(
        "date,reference,description,amount\n"
        "2026-12-01, ref1 ,Payment,100\n",
        encoding="utf-8",
    )

    result = load_transactions(csv_file, source="bank")

    assert result.iloc[0]["reference"] == "REF1"


def test_missing_columns_are_rejected(tmp_path):
    csv_file = tmp_path / "transactions.csv"
    csv_file.write_text(
        "date,reference,amount\n"
        "2026-12-01,REF1,100\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        load_transactions(csv_file, source="bank")


def test_invalid_amount_is_rejected(tmp_path):
    csv_file = tmp_path / "transactions.csv"
    csv_file.write_text(
        "date,reference,description,amount\n"
        "2026-12-01,REF1,Payment,invalid\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError):
        load_transactions(csv_file, source="bank")


def test_duplicate_references_are_matched_one_to_one():
    bank = pd.DataFrame([
        {"date": "2026-12-01", "reference": "REF1", "description": "First", "amount": 100.00},
        {"date": "2026-12-02", "reference": "REF1", "description": "Second", "amount": 100.00},
    ])
    ledger = pd.DataFrame([
        {"date": "2026-12-01", "reference": "REF1", "description": "First", "amount": 100.00},
    ])

    result = reconcile(bank, ledger)

    assert result["status"].tolist() == ["matched", "bank_only"]


def test_probable_match_uses_amount_and_date():
    bank = pd.DataFrame([
        {"date": "2026-12-01", "reference": "BANK-REF", "description": "Payment", "amount": 100.00},
    ])
    ledger = pd.DataFrame([
        {"date": "2026-12-02", "reference": "LEDGER-REF", "description": "Payment", "amount": 100.00},
    ])

    result = reconcile(bank, ledger)

    assert result["status"].tolist() == ["probable_match"]
    assert result.iloc[0]["match_method"] == "amount_and_date"


def test_transactions_outside_date_tolerance_are_not_matched():
    bank = pd.DataFrame([
        {"date": "2026-12-01", "reference": "BANK-REF", "description": "Payment", "amount": 100.00},
    ])
    ledger = pd.DataFrame([
        {"date": "2026-12-10", "reference": "LEDGER-REF", "description": "Payment", "amount": 100.00},
    ])

    result = reconcile(bank, ledger, max_date_difference_days=3)

    assert set(result["status"]) == {"bank_only", "ledger_only"}


def test_ambiguous_candidates_are_not_automatically_matched():
    bank = pd.DataFrame([
        {"date": "2026-12-01", "reference": "BANK-REF", "description": "Payment", "amount": 100.00},
    ])
    ledger = pd.DataFrame([
        {"date": "2026-12-01", "reference": "LEDGER-1", "description": "Payment A", "amount": 100.00},
        {"date": "2026-12-02", "reference": "LEDGER-2", "description": "Payment B", "amount": 100.00},
    ])

    result = reconcile(bank, ledger)

    assert "probable_match" not in result["status"].tolist()
    assert result["status"].tolist().count("bank_only") == 1
    assert result["status"].tolist().count("ledger_only") == 2


def test_negative_date_tolerance_is_rejected():
    bank = pd.DataFrame(columns=["date", "reference", "description", "amount"])
    ledger = pd.DataFrame(columns=["date", "reference", "description", "amount"])

    with pytest.raises(ValueError):
        reconcile(bank, ledger, max_date_difference_days=-1)
