# Shadowfax P2 — Rider COD Cash Reconciliation

Reconciles expected COD amounts (`p2_expected_cod.csv` / `p2_expected_cod.csv.csv`) against rider collection records (`p2_collections.csv`) according to the rules in `ASSUMPTIONS.md`.

## Setup & Run

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Run Tests

```bash
python -m pytest -v
```
