"""Rider COD Cash Reconciliation engine."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd


def parse_amount(value: Any) -> float | None:
    """Parse numeric or comma-formatted amount strings safely."""
    if pd.isna(value):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).replace(",", "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def resolve_expected_csv_path(base_dir: Path | str = ".") -> Path:
    """Resolve p2_expected_cod.csv, falling back to p2_expected_cod.csv.csv if needed."""
    base = Path(base_dir)
    primary = base / "p2_expected_cod.csv"
    if primary.exists():
        return primary
    fallback = base / "p2_expected_cod.csv.csv"
    if fallback.exists():
        return fallback
    return primary


@dataclass
class ReconciliationResult:
    summary: dict[str, Any]
    rider_summary: pd.DataFrame
    anomalies: pd.DataFrame
    shipment_reconciliation: pd.DataFrame


def load_data(
    expected_path: Path | str,
    collections_path: Path | str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load expected COD and collections CSVs."""
    expected_df = pd.read_csv(expected_path, dtype=str)
    collections_df = pd.read_csv(collections_path, dtype=str)
    return expected_df, collections_df


def reconcile(
    expected_df: pd.DataFrame,
    collections_df: pd.DataFrame,
) -> ReconciliationResult:
    """Reconcile expected COD amounts against rider collections per ASSUMPTIONS.md."""
    exp = expected_df.copy()
    col = collections_df.copy()

    for col_name in ("shipment_id", "rider_id"):
        if col_name in exp.columns:
            exp[col_name] = exp[col_name].fillna("").astype(str).str.strip()
        if col_name in col.columns:
            col[col_name] = col[col_name].fillna("").astype(str).str.strip()

    if "mode" in col.columns:
        col["mode"] = col["mode"].fillna("").astype(str).str.strip().str.upper()
    if "collected_at" in col.columns:
        col["collected_at"] = col["collected_at"].fillna("").astype(str).str.strip()

    exp["expected_amount_num"] = exp["expected_amount"].apply(parse_amount).fillna(0.0)
    col["amount_num"] = col["amount"].apply(parse_amount)

    # Assumption 1: Exact duplicate collection records with identical values across all columns are deduplicated.
    raw_count = len(col)
    col_dedup = col.drop_duplicates(
        subset=["rider_id", "shipment_id", "amount", "mode", "collected_at"],
        keep="first",
    ).copy()
    deduplicated_count = raw_count - len(col_dedup)

    anomalies: list[dict[str, Any]] = []

    # Assumption 3: Negative collection amounts excluded from valid totals and flagged.
    invalid_neg_mask = col_dedup["amount_num"].isna() | (col_dedup["amount_num"] < 0)
    invalid_shipments = set(col_dedup.loc[invalid_neg_mask, "shipment_id"]) - {""}
    for _, row in col_dedup[invalid_neg_mask].iterrows():
        anomalies.append(
            {
                "shipment_id": row["shipment_id"],
                "rider_id": row["rider_id"],
                "expected_rider": "",
                "amount": row["amount_num"] if row["amount_num"] is not None else row["amount"],
                "expected_amount": None,
                "mode": row["mode"],
                "collected_at": row["collected_at"],
                "reason": "INVALID_NEGATIVE_AMOUNT",
                "details": f"Excluded invalid/negative collection amount {row['amount']}.",
            }
        )

    valid_col = col_dedup[~invalid_neg_mask].copy()

    exp_by_ship = exp.set_index("shipment_id").to_dict(orient="index")
    expected_shipments = set(exp["shipment_id"])

    # Assumption 5: Unknown shipments flagged as UNKNOWN_SHIPMENT and excluded from matched reconciliation.
    unknown_mask = ~valid_col["shipment_id"].isin(expected_shipments)
    for _, row in valid_col[unknown_mask].iterrows():
        anomalies.append(
            {
                "shipment_id": row["shipment_id"],
                "rider_id": row["rider_id"],
                "expected_rider": "",
                "amount": float(row["amount_num"]),
                "expected_amount": None,
                "mode": row["mode"],
                "collected_at": row["collected_at"],
                "reason": "UNKNOWN_SHIPMENT",
                "details": "Shipment not found in expected COD.",
            }
        )

    matched_col = valid_col[~unknown_mask].copy()

    # Assumption 4 & 11: Rider mismatches flagged; collections remain attributed to actual collecting rider.
    for _, row in matched_col.iterrows():
        sid = row["shipment_id"]
        exp_rider = exp_by_ship[sid]["rider_id"]
        if row["rider_id"] != exp_rider:
            anomalies.append(
                {
                    "shipment_id": sid,
                    "rider_id": row["rider_id"],
                    "expected_rider": exp_rider,
                    "amount": float(row["amount_num"]),
                    "expected_amount": float(exp_by_ship[sid]["expected_amount_num"]),
                    "mode": row["mode"],
                    "collected_at": row["collected_at"],
                    "reason": "RIDER_MISMATCH",
                    "details": f"Collected by {row['rider_id']} instead of expected {exp_rider}.",
                }
            )

    # Also check rider mismatch on invalid negative rows if shipment exists in expected
    for a in anomalies:
        if a["reason"] == "INVALID_NEGATIVE_AMOUNT" and a["shipment_id"] in exp_by_ship:
            a["expected_rider"] = exp_by_ship[a["shipment_id"]]["rider_id"]
            a["expected_amount"] = float(exp_by_ship[a["shipment_id"]]["expected_amount_num"])

    # Assumption 2: Multiple collections for same shipment with different timestamps retained, summed, flagged.
    ship_groups = matched_col.groupby("shipment_id")
    shipment_rows: list[dict[str, Any]] = []

    for _, exp_row in exp.iterrows():
        sid = exp_row["shipment_id"]
        exp_rider = exp_row["rider_id"]
        exp_amt = float(exp_row["expected_amount_num"])

        if sid in ship_groups.groups:
            grp = ship_groups.get_group(sid)
            col_amt = float(grp["amount_num"].sum())
            col_riders = ", ".join(sorted(set(grp["rider_id"])))
            modes = ", ".join(sorted(set(grp["mode"])))
            col_count = len(grp)

            if col_count > 1:
                for _, crow in grp.iterrows():
                    anomalies.append(
                        {
                            "shipment_id": sid,
                            "rider_id": crow["rider_id"],
                            "expected_rider": exp_rider,
                            "amount": float(crow["amount_num"]),
                            "expected_amount": exp_amt,
                            "mode": crow["mode"],
                            "collected_at": crow["collected_at"],
                            "reason": "MULTIPLE_COLLECTIONS",
                            "details": f"Multiple valid collections ({col_count}) for shipment {sid}; summed={col_amt}.",
                        }
                    )

            variance = col_amt - exp_amt
            if variance > 1e-9:
                anomalies.append(
                    {
                        "shipment_id": sid,
                        "rider_id": col_riders,
                        "expected_rider": exp_rider,
                        "amount": col_amt,
                        "expected_amount": exp_amt,
                        "mode": modes,
                        "collected_at": "",
                        "reason": "OVER_COLLECTION",
                        "details": f"Collected {col_amt} vs expected {exp_amt} (+{variance:.2f}).",
                    }
                )
            elif variance < -1e-9:
                anomalies.append(
                    {
                        "shipment_id": sid,
                        "rider_id": col_riders,
                        "expected_rider": exp_rider,
                        "amount": col_amt,
                        "expected_amount": exp_amt,
                        "mode": modes,
                        "collected_at": "",
                        "reason": "SHORT_COLLECTION",
                        "details": f"Collected {col_amt} vs expected {exp_amt} ({variance:.2f}).",
                    }
                )

            if abs(variance) <= 1e-9:
                status = "INVALID_COLLECTION" if sid in invalid_shipments else "MATCHED"
            else:
                status = "OVER_COLLECTION" if variance > 0 else "SHORT_COLLECTION"

            shipment_rows.append(
                {
                    "shipment_id": sid,
                    "expected_rider": exp_rider,
                    "collecting_rider": col_riders,
                    "expected_amount": exp_amt,
                    "collected_amount": col_amt,
                    "variance": variance,
                    "collection_count": col_count,
                    "status": status,
                }
            )
        else:
            # Assumption 6 & 10: Zero expected amount -> ZERO_COD (no missing-payment alert).
            # Positive expected amount -> MISSING_COLLECTION.
            if exp_amt == 0:
                status = "ZERO_COD"
            else:
                status = "MISSING_COLLECTION"
                anomalies.append(
                    {
                        "shipment_id": sid,
                        "rider_id": exp_rider,
                        "expected_rider": exp_rider,
                        "amount": 0.0,
                        "expected_amount": exp_amt,
                        "mode": "",
                        "collected_at": "",
                        "reason": "MISSING_COLLECTION",
                        "details": f"No valid collection found for expected amount {exp_amt}.",
                    }
                )

            shipment_rows.append(
                {
                    "shipment_id": sid,
                    "expected_rider": exp_rider,
                    "collecting_rider": "",
                    "expected_amount": exp_amt,
                    "collected_amount": 0.0,
                    "variance": -exp_amt,
                    "collection_count": 0,
                    "status": status,
                }
            )

    # Rider-wise summary (Assumption 4, 8, 12)
    all_riders = sorted(set(exp["rider_id"]).union(set(valid_col["rider_id"])) - {""})
    rider_rows: list[dict[str, Any]] = []
    for rider in all_riders:
        r_exp = float(exp.loc[exp["rider_id"] == rider, "expected_amount_num"].sum())
        r_col_df = valid_col[valid_col["rider_id"] == rider]
        r_col = float(r_col_df["amount_num"].sum())
        r_cash = float(r_col_df.loc[r_col_df["mode"] == "CASH", "amount_num"].sum())
        r_upi = float(r_col_df.loc[r_col_df["mode"] == "UPI", "amount_num"].sum())
        rider_rows.append(
            {
                "rider_id": rider,
                "expected_amount": r_exp,
                "collected_amount": r_col,
                "difference": r_col - r_exp,
                "cash_collected": r_cash,
                "upi_collected": r_upi,
            }
        )

    rider_summary_df = pd.DataFrame(rider_rows)
    anomalies_df = pd.DataFrame(
        anomalies,
        columns=[
            "shipment_id",
            "rider_id",
            "expected_rider",
            "amount",
            "expected_amount",
            "mode",
            "collected_at",
            "reason",
            "details",
        ],
    )
    shipment_reconciliation_df = pd.DataFrame(shipment_rows)

    total_expected = float(exp["expected_amount_num"].sum())
    total_collected = float(valid_col["amount_num"].sum())
    total_cash = float(valid_col.loc[valid_col["mode"] == "CASH", "amount_num"].sum())
    total_upi = float(valid_col.loc[valid_col["mode"] == "UPI", "amount_num"].sum())

    summary = {
        "total_expected_shipments": len(exp),
        "raw_collection_rows": raw_count,
        "deduplicated_rows": deduplicated_count,
        "valid_collection_rows": len(valid_col),
        "total_expected_amount": total_expected,
        "total_collected_amount": total_collected,
        "net_difference": total_collected - total_expected,
        "total_cash_collected": total_cash,
        "total_upi_collected": total_upi,
        "total_anomalies": len(anomalies_df),
    }

    return ReconciliationResult(
        summary=summary,
        rider_summary=rider_summary_df,
        anomalies=anomalies_df,
        shipment_reconciliation=shipment_reconciliation_df,
    )
