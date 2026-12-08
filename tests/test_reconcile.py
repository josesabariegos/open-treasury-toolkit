import pandas as pd

from treasury_toolkit.reconcile import reconcile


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

    assert result["status"].tolist() == ["matched", "bank_only", "ledger_only"]
