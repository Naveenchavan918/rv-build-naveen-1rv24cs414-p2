"""Unit and integration tests for Rider COD Cash Reconciliation."""

from pathlib import Path
import pandas as pd

from reconciliation import load_data, parse_amount, reconcile, resolve_expected_csv_path


def test_parse_amount_comma_and_invalid():
    assert parse_amount("1,250") == 1250.0
    assert parse_amount(" 499 ") == 499.0
    assert parse_amount("-200") == -200.0
    assert parse_amount("") is None
    assert parse_amount(None) is None
    assert parse_amount("abc") is None


def test_exact_duplicate_deduplication_and_multiple_collections():
    exp = pd.DataFrame(
        [
            {"shipment_id": "S1", "rider_id": "R1", "expected_amount": "1000"},
            {"shipment_id": "S2", "rider_id": "R2", "expected_amount": "300"},
        ]
    )
    col = pd.DataFrame(
        [
            {"rider_id": "R1", "shipment_id": "S1", "amount": "1000", "mode": "UPI", "collected_at": "2026-12-05 10:00"},
            {"rider_id": "R1", "shipment_id": "S1", "amount": "1000", "mode": "UPI", "collected_at": "2026-12-05 10:00"},
            {"rider_id": "R2", "shipment_id": "S2", "amount": "300", "mode": "CASH", "collected_at": "2026-12-05 11:00"},
            {"rider_id": "R2", "shipment_id": "S2", "amount": "300", "mode": "CASH", "collected_at": "2026-12-05 12:00"},
        ]
    )
    res = reconcile(exp, col)
    assert res.summary["deduplicated_rows"] == 1
    s1 = res.shipment_reconciliation[res.shipment_reconciliation["shipment_id"] == "S1"].iloc[0]
    assert s1["collected_amount"] == 1000.0
    assert s1["status"] == "MATCHED"

    s2 = res.shipment_reconciliation[res.shipment_reconciliation["shipment_id"] == "S2"].iloc[0]
    assert s2["collected_amount"] == 600.0
    assert s2["status"] == "OVER_COLLECTION"
    assert "MULTIPLE_COLLECTIONS" in set(res.anomalies["reason"])
    assert "OVER_COLLECTION" in set(res.anomalies["reason"])


def test_negative_unknown_mismatch_missing_and_zero_cod():
    exp = pd.DataFrame(
        [
            {"shipment_id": "S1", "rider_id": "R1", "expected_amount": "500"},
            {"shipment_id": "S2", "rider_id": "R2", "expected_amount": "300"},
            {"shipment_id": "S3", "rider_id": "R3", "expected_amount": "0"},
        ]
    )
    col = pd.DataFrame(
        [
            {"rider_id": "R2", "shipment_id": "S1", "amount": "-100", "mode": "UPI", "collected_at": "2026-12-05 10:00"},
            {"rider_id": "R2", "shipment_id": "S1", "amount": "1,250", "mode": "CASH", "collected_at": "2026-12-05 10:05"},
            {"rider_id": "R1", "shipment_id": "UNKNOWN1", "amount": "200", "mode": "CASH", "collected_at": "2026-12-05 11:00"},
        ]
    )
    res = reconcile(exp, col)
    reasons = set(res.anomalies["reason"])
    assert {"INVALID_NEGATIVE_AMOUNT", "RIDER_MISMATCH", "UNKNOWN_SHIPMENT", "MISSING_COLLECTION", "OVER_COLLECTION"} <= reasons

    # S3 has 0 expected -> ZERO_COD, not MISSING_COLLECTION
    s3 = res.shipment_reconciliation[res.shipment_reconciliation["shipment_id"] == "S3"].iloc[0]
    assert s3["status"] == "ZERO_COD"
    missing_sids = set(res.anomalies[res.anomalies["reason"] == "MISSING_COLLECTION"]["shipment_id"])
    assert missing_sids == {"S2"}

    # R2 collected 1250 CASH (negative -100 excluded), R1 collected 200 CASH (unknown shipment)
    r2 = res.rider_summary[res.rider_summary["rider_id"] == "R2"].iloc[0]
    assert r2["collected_amount"] == 1250.0
    assert r2["cash_collected"] == 1250.0


def test_project_csv_integration():
    base = Path(".")
    exp_path = resolve_expected_csv_path(base)
    col_path = base / "p2_collections.csv"
    exp_df, col_df = load_data(exp_path, col_path)
    res = reconcile(exp_df, col_df)

    assert res.summary["total_expected_shipments"] == 26
    assert res.summary["raw_collection_rows"] == 27
    assert res.summary["deduplicated_rows"] == 1
    assert res.summary["valid_collection_rows"] == 25
    assert res.summary["total_anomalies"] > 0

    sf3007 = res.shipment_reconciliation[res.shipment_reconciliation["shipment_id"] == "SF3007"].iloc[0]
    assert sf3007["collected_amount"] == 799.0
    assert sf3007["variance"] == 0.0
    assert sf3007["status"] == "INVALID_COLLECTION"
