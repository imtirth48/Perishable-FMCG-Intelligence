# FreshPulse — Perishable FMCG Intelligence (Retailer Edition)

FreshPulse is a Python + Streamlit + SQLite prototype for retailers managing short-shelf-life FMCG. It joins quantitative retail/inventory analysis with consumer intelligence and practical surplus/waste operations.

## Modules

1. **Executive Dashboard** — six charts: category sales, waste exposure, consumer switching, inventory life-stage, product health, and consumer sentiment. Includes core retailer KPIs and a rule-based action queue.
2. **Inventory & Expiry** — batch-level shelf-life timeline, FEFO register, expired stock and critical stock view.
3. **Waste & Surplus** — estimated surplus opportunities, markdown / transfer / donation planning, actual waste recording, and action status management.
4. **NGO & Redistribution** — partner directory, accepted category and capacity fields, donation request tracking, pickup scheduling, pickup and delivered statuses.
5. **Sales & Category** — category scorecards, sales trend, consumer product switching.
6. **Product Health** — detailed freshness, demand momentum and consumer rating components.
7. **Consumer Intelligence** — feedback sentiment, product attribute analysis and comments.
8. **Reports & Impact** — actual waste quantity/cost, completed markdown actions, transfer units and delivered donations.
9. **Data Management** — local SQLite table counts, CSV import/export and templates.

## Run on Windows

1. Install Python 3.11 or newer. Python 3.12 is recommended: https://www.python.org/downloads/
2. Extract the ZIP into a new folder.
3. Double-click `run_app.bat`.
4. The launcher selects Python 3.12 first, then 3.13, then 3.11; it creates `.venv` and installs the dependencies.
5. Streamlit opens at a local URL, usually `http://localhost:8501`.

No manual `pip install` is required. First launch requires internet for dependency installation.

### Run manually from CMD

```cmd
cd /d "C:\path\to\Perishable-FMCG-Intelligence-v3"
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m streamlit run app.py
```

## Run on macOS / Linux

```bash
chmod +x run_app.sh
./run_app.sh
```

Python 3.11+ is required. SQLite ships with Python; no external database server is needed.

## Application stack

- Python
- Streamlit
- Pandas
- Plotly
- SQLite
- openpyxl for Excel exports

## Retailer workflows and inventory accounting

- Recording an actual waste event writes a `waste_events` record and deducts the written-off quantity from the selected stock batch.
- Creating a markdown or transfer action sets it to `Planned`. No stock changes until a user completes the action.
- Completing a markdown action deducts the quantity from the batch and counts it as markdown units sold in the impact report.
- Completing a transfer deducts the source batch and creates a destination-store batch with the original expiry date.
- Creating a donation action also creates a redistribution transaction. Stock is deducted only after the transaction reaches `Delivered`.
- Rejected donation requests cancel the related planned action.
- Completed movements cannot be reversed in this prototype. Correct mistakes through an explicit adjustment process in a future version, not by editing database rows manually.

## Surplus estimation

The action queue uses a simple **FEFO-oriented, rule-based heuristic**:
- calculate average daily sales over the latest 14 days for the same product and store;
- sort available batches by earliest expiry;
- allocate estimated demand against the earlier-expiry batches first;
- show the remaining estimated quantity as potential surplus for investigation.

This is **not a machine-learning forecast and not confirmed waste**. It is a planning signal that a retailer must validate before acting. Insufficient sales history can understate or overstate risk.

## Product Health Index

The prototype product health index uses:
- Freshness proxy: 40%
- Demand momentum: 35%
- Consumer rating: 25%

This is an exploratory, portfolio-specific indicator, not a food-safety certification or industry standard. Scores and thresholds require business validation. Missing evidence uses a neutral placeholder in this prototype.

## Data files and templates

Database file is created locally at `data/perishable_fmcg.db` on first launch. It is excluded from the ZIP and `.gitignore`.

CSV templates are in `data/templates/`. Product IDs and batch IDs must reconcile across related tables.

Core tables:
- `products`
- `inventory`
- `sales`
- `purchase_journey`
- `consumer_feedback`

Operational tables:
- `waste_events`
- `surplus_actions`
- `redistribution_partners`
- `redistribution_transactions`

## Tests

From the extracted project folder:

```cmd
python -m unittest discover -s tests -v
```

Tests cover data generation, category metrics, Excel export, inventory enrichment, waste stock write-off, markdown completion, transfer stock movement, donation delivery and surplus estimation.

## Important data boundaries

- All bundled data is **synthetic demonstration data**, not actual sales, inventory, consumer research, waste or donations.
- A purchase-journey flow requires collected intended-product and purchased-product observations; it cannot be inferred from aggregate sales.
- Sentiment labels are sample labels provided in the feedback table; free-text sentiment modelling is not yet implemented.
- Food donation must comply with applicable food-safety, temperature, packaging, traceability and partner acceptance requirements. The prototype does not certify food as safe or eligible.
- Use only public, licensed, anonymized or otherwise approved datasets. Never upload employer-confidential information, personal customer data or proprietary code.
"# Perishable-FMCG-Intelligence" 
