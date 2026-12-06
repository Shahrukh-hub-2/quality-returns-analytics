# Quality Returns Analytics Pipeline

A repeatable pandas pipeline that turns five messy retail files (returns, orders, product master, refunds, calendar) into a clean, reconciled returns-vs-refunds analysis, with a machine-learning forecast.

## What it does

| Step | Chunk | What happens |
|---|---|---|
| Settings | 01 | Folder, required columns, grain of each file, business rules |
| Tools | 02-04 | Audit trail, ID/text/number cleaning, date reading, duplicate handling |
| Load + profile | 05 | Reads every column as text, checks columns, adds `source_row` for tracing |
| Clean keys | 06 | Learns ID formats from the data (e.g. `ORD` + 8 digits) and rebuilds every ID |
| Clean dates | 07 | Learns day-first vs month-first per separator from the data; labels Valid / Ambiguous / Invalid / Missing / Out Of Range |
| Duplicates | 08 | Exact copies removed; same-ID copies merged (most complete kept); possible duplicates flagged |
| Missing values | 09 | Filled only from safe sources (qty x price, same order, order line); otherwise labelled or flagged |
| Checks | 10 | Orphans, style mismatches, malformed IDs, value mismatches, other currencies |
| Joins + analysis | 11 | Returns -> orders / products / calendar (validated, row-count checked); returns vs refunds per order with business classification |
| Proof + reports | 12 | Source-to-output reconciliation, 12 validation checks, exception report, management summary |
| Forecast | 13 | Random Forest vs simple baselines, tested on held-back months; best method forecasts 6 months |

## Key design decisions

- **Grain first.** Orders = one row per order line (`order_id + style_code`); returns per `return_id`; refunds per `refund_id` (order level, no style).
- **No row multiplication.** Every join uses `validate=` and a row-count check. Refunds and returns are summed per order before they are compared.
- **Nothing dropped silently.** Every removed or flagged record is in the exception report with its source row.
- **Reconciliation.** Source - logged duplicates + listed filled-in values = output, for rows, quantities and money.
- **Honest ML.** The model must beat "last month" and "3-month average" on held-back months, or the simpler method is used.

## How to run

```bash
pip install -r requirements.txt
```

1. Put the five CSV files in a `data` folder (file names must contain `return`, `order`, `product`, `refund`, `calendar`).
2. Open `Quality_Returns_Pipeline.ipynb` and **Run All**, or run the chunks 01-13 in order.
3. Results appear in `data/output/run_<date_time>/`.

## Outputs

| File | Contents |
|---|---|
| `01_data_quality_assessment.xlsx` | Profile before/after, issues and how each was handled, ID and date rules |
| `02_exception_report.xlsx` / `.csv` | Every unmatched, incomplete or inconsistent record |
| `03_consolidated_return_lines.csv` | One row per return, with order, product and calendar details |
| `03_order_return_vs_refund.csv` | One row per order with returns, refunds and classification |
| `04_reconciliation.xlsx` | Source-to-output reconciliation and validation checks |
| `05_management_summary.xlsx` | KPIs, returns vs refunds, trends by month, category, reason, channel |
| `06_forecast.xlsx` / `06_forecast_chart.png` | Forecast, accuracy test, feature importance |

Data files are not included in this repository.
