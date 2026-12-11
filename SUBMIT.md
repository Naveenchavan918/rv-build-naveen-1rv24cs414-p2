# Submission Notes — P2 Rider COD Cash Reconciliation

## 1. How to run
```bash
pip install -r requirements.txt
streamlit run app.py
```
To run the test suite:
```bash
python -m pytest -v
```

## 2. My first prompt
> We are building my Shadowfax placement assessment project: P2 - Rider COD Cash Reconciliation.
> ...
> FIRST, show me:
> - Your understanding of the assignment.
> - CSV data summary.
> - Actual anomalies with shipment IDs.
> - Questions requiring my business decisions.
> Wait for my approval before proceeding.
> Remember: The first Git commit must contain ONLY ASSUMPTIONS.md, as required by the assessment.

## 3. Assumptions I made
See `ASSUMPTIONS.md` (committed as the first commit):
- Exact duplicate collection rows (e.g., `SF3005`) are deduplicated.
- Multiple collections with different timestamps (e.g., `SF3009`) are retained, summed, and flagged as `MULTIPLE_COLLECTIONS`.
- Negative collection amounts (e.g., `SF3007`, `R4`, `-200`) are excluded from valid totals and flagged as `INVALID_NEGATIVE_AMOUNT`.
- Rider mismatches (`SF3022`, `SF3007`) are flagged while keeping collections attributed to the actual collecting rider.
- Unknown shipments (`SF3999`) are flagged as `UNKNOWN_SHIPMENT` and excluded from matched shipment reconciliation.
- Zero expected amounts (`SF3100`) are treated as `ZERO_COD` with no missing-payment alert.
- Non-zero variances are flagged as `OVER_COLLECTION` or `SHORT_COLLECTION`.
- Both `CASH` and `UPI` contribute to valid collections with separate breakdowns.
- Comma-formatted amounts (`1,250`) are parsed as `1250`.

## 4. One thing the AI got wrong and how I caught it
When first inspecting the workspace, the expected COD file was named `p2_expected_cod.csv.csv` (double `.csv.csv` extension) rather than `p2_expected_cod.csv`, which caused the initial inspection script looking for `p2_expected_cod.csv` to fail with `FileNotFoundError`. Listing the workspace files revealed the exact filename, so `resolve_expected_csv_path` in `reconciliation.py` was written to check `p2_expected_cod.csv` first and fall back to `p2_expected_cod.csv.csv` without modifying the original file.

## 5. One bug I hit and how I fixed it
Running `pytest -v` directly failed during test collection with `ModuleNotFoundError: No module named 'reconciliation'` because the project root was not on `sys.path`. Running `python -m pytest -v` resolved the import path and all 4 tests passed.

## 6. What I would do with more time
- Add interactive drill-down in the Streamlit dashboard to inspect individual collection timestamps per shipment.
- Support uploading custom expected/collections CSV pairs directly in the UI for ad-hoc reconciliation runs.
- Add exportable rider settlement sign-off reports.
