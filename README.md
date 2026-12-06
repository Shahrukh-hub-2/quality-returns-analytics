# Quality Returns Analytics Pipeline

**Python (pandas, scikit-learn) pipeline that cleans five messy retail files, matches every return to its order and refund, flags where money doesn't add up, and forecasts the next 6 months of returns and refunds.**

![Forecast chart](images/forecast_chart.png)

## Results

Run on a 120,000-return test dataset (90,000 orders, 86,000 refunds, 12,000 products):

| What | Result |
|---|---|
| Bad or unreadable dates fixed | 90,901 → 0 |
| Returns matched to an order line | 96% |
| Duplicate records removed (all logged) | 3,000 |
| Validation checks passed | 21 of 21 |
| Records sent to the exception report | 11,541 errors, 235,956 warnings |
| Source-to-output reconciliation | Rows, units and money all balance |

**Returns vs refunds, per order:**

| Classification | Orders |
|---|---|
| Returned - Not Refunded | 27,013 |
| Other Currency - Not Compared | 18,605 |
| Under-Refunded | 13,370 |
| No Return Or Refund | 9,584 |
| Refund Without Valid Return | 9,229 |
| Over-Refunded | 6,472 |
| Orphan Order (refund/return with no order) | 4,300 |
| Return Rejected - No Refund | 2,001 |
| Returned - Refund Pending | 1,855 |
| Refund Not Completed | 1,824 |

**Forecast test (last 6 months held back):** simple methods beat the Random Forest on this data, so the pipeline picked them:

| Target | Random Forest error | Best method | Its error |
|---|---|---|---|
| Refunds paid (GBP / month) | 5.9% | Last month | 3.8% |
| Units returned / month | 3.9% | 3-month average | 2.5% |

## Try it yourself (fake sample data)

The real data files are not shared. To run the pipeline, create a small fake dataset first:

```bash
pip install -r requirements.txt
python make_sample_data.py      # writes 5 fake, deliberately messy CSVs to data/
```

Then open `Quality_Returns_Pipeline.ipynb` and **Run All**. Results appear in `data/output/run_<date_time>/`.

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

Real data files are not included in this repository; `make_sample_data.py` creates fake ones.
