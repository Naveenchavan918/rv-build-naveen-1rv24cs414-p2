"""Streamlit dashboard for Shadowfax P2 Rider COD Cash Reconciliation."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from reconciliation import load_data, reconcile, resolve_expected_csv_path

st.set_page_config(page_title="Shadowfax P2 - Rider COD Cash Reconciliation", layout="wide")
st.title("Shadowfax P2 — Rider COD Cash Reconciliation")

base_dir = Path(".")
expected_path = resolve_expected_csv_path(base_dir)
collections_path = base_dir / "p2_collections.csv"

if not expected_path.exists() or not collections_path.exists():
    st.error(
        f"Missing required CSV files in {base_dir.resolve()}. "
        "Expected p2_expected_cod.csv (or p2_expected_cod.csv.csv) and p2_collections.csv."
    )
    st.stop()

expected_df, collections_df = load_data(expected_path, collections_path)
result = reconcile(expected_df, collections_df)
summary = result.summary

# Overall summary metrics
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Expected COD", f"₹{summary['total_expected_amount']:,.2f}")
col2.metric("Valid Collected", f"₹{summary['total_collected_amount']:,.2f}")
col3.metric("Net Difference", f"₹{summary['net_difference']:,.2f}")
col4.metric("Deduplicated Rows", summary["deduplicated_rows"])
col5.metric("Total Anomalies", summary["total_anomalies"])

# Payment-mode breakdown
st.subheader("Payment Mode Breakdown")
m1, m2 = st.columns(2)
m1.metric("CASH Collected", f"₹{summary['total_cash_collected']:,.2f}")
m2.metric("UPI Collected", f"₹{summary['total_upi_collected']:,.2f}")

# Sidebar / inline filters
st.sidebar.header("Filters")
rider_options = ["All"] + sorted(result.rider_summary["rider_id"].tolist())
selected_rider = st.sidebar.selectbox("Rider", rider_options)

anomaly_reasons = ["All"] + sorted(result.anomalies["reason"].dropna().unique().tolist())
selected_reason = st.sidebar.selectbox("Anomaly Type", anomaly_reasons)

# Rider-wise reconciliation table
st.subheader("Rider-wise Reconciliation")
rider_df = result.rider_summary.copy()
if selected_rider != "All":
    rider_df = rider_df[rider_df["rider_id"] == selected_rider]
st.dataframe(rider_df, use_container_width=True, hide_index=True)

# Shipment-level anomaly table
st.subheader("Shipment-level Anomalies")
anom_df = result.anomalies.copy()
if selected_rider != "All":
    anom_df = anom_df[
        (anom_df["rider_id"].astype(str).str.contains(selected_rider, na=False))
        | (anom_df["expected_rider"] == selected_rider)
    ]
if selected_reason != "All":
    anom_df = anom_df[anom_df["reason"] == selected_reason]

st.dataframe(anom_df, use_container_width=True, hide_index=True)

# CSV downloads
st.subheader("Download Reconciliation Results")
d1, d2, d3 = st.columns(3)
d1.download_button(
    "Download Rider Summary CSV",
    data=rider_df.to_csv(index=False).encode("utf-8"),
    file_name="rider_reconciliation_summary.csv",
    mime="text/csv",
)
d2.download_button(
    "Download Anomalies CSV",
    data=anom_df.to_csv(index=False).encode("utf-8"),
    file_name="shipment_anomalies.csv",
    mime="text/csv",
)
d3.download_button(
    "Download Shipment Reconciliation CSV",
    data=result.shipment_reconciliation.to_csv(index=False).encode("utf-8"),
    file_name="shipment_reconciliation.csv",
    mime="text/csv",
)
