# ============================================================================
# CHUNK 12 of 12 - RECONCILIATION, REPORTS AND EXPORT
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell and run it. This is the last chunk.
# WHAT IT DOES: Checks source = removed + output for rows, qty and money, runs 12 validation checks, builds the exception report and management summary, saves all files.
# YOU WILL SEE: Reconciliation table (all PASS), the KPIs, the list of saved files and the run summary.
# ============================================================================

# ## STEP 13: Reconciliation and validation
# Proves nothing was lost or doubled:
# **source = removed duplicates + output**, for rows, quantities and money.
# Values filled in during cleaning (for example `qty × price`) are listed so any difference is explained.

clean = {"returns": returns, "orders": orders, "products": products, "refunds": refunds, "calendar": calendar}
measures = {"returns": ["return_quantity"], "orders": ["quantity", "sales_value"],
            "refunds": ["refund_amount"], "products": [], "calendar": []}
ledger_df = pd.DataFrame(ledger, columns=["table", "column", "step", "rows", "amount"])

recon_rows = []
for t in clean:
    ex, key = removed[t]
    recon_rows.append({"table": t, "measure": "rows", "source": len(raw[t]), "less_exact_duplicates": len(ex),
                       "less_business_key_duplicates": len(key), "plus_filled_or_derived": 0,
                       "expected_output": len(raw[t]) - len(ex) - len(key), "actual_output": len(clean[t])})
    for col in measures[t]:
        src = parse_number(raw[t][col])[0].sum()
        added = ledger_df.loc[(ledger_df["table"] == t) & (ledger_df["column"] == col), "amount"].sum()
        exp = src - ex[col].sum() - key[col].sum() + added
        recon_rows.append({"table": t, "measure": col, "source": round(src, 2),
                           "less_exact_duplicates": round(ex[col].sum(), 2),
                           "less_business_key_duplicates": round(key[col].sum(), 2),
                           "plus_filled_or_derived": round(added, 2), "expected_output": round(exp, 2),
                           "actual_output": round(clean[t][col].sum(), 2)})
reconciliation = pd.DataFrame(recon_rows)
reconciliation["unexplained_difference"] = (reconciliation["actual_output"] - reconciliation["expected_output"]).round(2)
reconciliation["status"] = np.where(reconciliation["unexplained_difference"].abs() <= MONEY_TOLERANCE, "PASS", "FAIL")

# ---- validation checks on the joined outputs ----
ref_with_order = refunds.dropna(subset=["order_id"])
checks = [
    ("Every return appears once in return lines", len(return_lines), len(returns)),
    ("Return quantity unchanged by joins", return_lines["return_quantity"].sum(), returns["return_quantity"].sum()),
    ("Order-level return qty = return lines with an order_id",
     order_recon["return_qty"].sum(), return_lines.dropna(subset=["order_id"])["return_quantity"].sum()),
    ("Order-level refund total = refunds with an order_id",
     order_recon["refund_amount_total"].sum(), ref_with_order["refund_amount"].sum()),
    ("Refund buckets add up to the total (paid + pending + failed + unknown + other currency)",
     order_recon[["refund_paid", "refund_pending", "refund_failed", "refund_unknown", "refund_other_currency"]].sum().sum(),
     ref_with_order["refund_amount"].sum()),
    ("Order-level sales value = orders with an order_id",
     order_recon["order_value"].sum(), orders.dropna(subset=["order_id"])["sales_value"].sum()),
    ("Order-level table has one row per order", order_recon["order_id"].nunique(), len(order_recon)),
    ("Returns: one row per return_id", returns["return_id"].nunique(), returns["return_id"].notna().sum()),
    ("Orders: one row per order line", len(order_lines.drop_duplicates(["order_id", "style_code"])), len(order_lines)),
    ("Products: one row per style", products["style_code"].nunique(), products["style_code"].notna().sum()),
    ("Refunds: one row per refund_id", refunds["refund_id"].nunique(), refunds["refund_id"].notna().sum()),
    ("Calendar: one row per date", calendar["calendar_date"].nunique(), calendar["calendar_date"].notna().sum()),
]
validation = pd.DataFrame(checks, columns=["check", "value_a", "value_b"])
validation["difference"] = (validation["value_a"] - validation["value_b"]).round(2)
validation["status"] = np.where(validation["difference"].abs() <= MONEY_TOLERANCE, "PASS", "FAIL")

print(reconciliation.to_string(index=False))
print()
print(validation[["check", "difference", "status"]].to_string(index=False))
if (reconciliation["status"] == "FAIL").any() or (validation["status"] == "FAIL").any():
    print("\n*** WARNING: at least one check FAILED. Review before sharing the outputs. ***")

print("STEP 13 COMPLETED - Reconciliation and validation")

# ## STEP 14: Build the exception report and management summary

exceptions = pd.concat(exception_frames, ignore_index=True)
severity_order = {"Error": 0, "Warning": 1, "Removed": 2, "Info": 3}
exception_summary = (exceptions.groupby(["severity", "source_table", "exception_type", "action_taken"])
                     .size().rename("records").reset_index())
exception_summary["explanation"] = exception_summary["exception_type"].map(EXCEPTION_INFO)
exception_summary = exception_summary.sort_values(
    ["severity", "records"], key=lambda s: s.map(severity_order) if s.name == "severity" else -s)
exceptions = exceptions.sort_values(["severity", "exception_type", "source_table", "source_row"],
                                    key=lambda s: s.map(severity_order) if s.name == "severity" else s)
records_with_error = exceptions[exceptions["severity"] == "Error"].groupby("source_table")["source_row"].nunique()

# ---- headline KPIs ----
matched = return_lines[return_lines["match_status"] == "Matched"]
sold_by_line = order_lines.merge(products[["style_code", "category", "product_area"]], on="style_code", how="left")
kpis = pd.DataFrame([
    ("Orders", orders["order_id"].nunique()),
    ("Units sold", orders["quantity"].sum()),
    ("Sales value", orders["sales_value"].sum()),
    ("Returns (records)", len(returns)),
    ("Units returned", returns["return_quantity"].sum()),
    ("Return value", return_lines["return_value"].sum()),
    ("Return rate % (units, matched lines)", matched["return_quantity"].sum() / orders["quantity"].sum() * 100),
    ("Returns matched to an order line %", len(matched) / len(returns) * 100),
    ("Expected refund (valid returns)", order_recon["expected_refund"].sum()),
    (f"Refunds paid ({BASE_CURRENCY})", order_recon["refund_paid"].sum()),
    ("Refunds pending", order_recon["refund_pending"].sum()),
    ("Refunds failed", order_recon["refund_failed"].sum()),
    ("Refunds in other currencies", order_recon["refund_other_currency"].sum()),
    ("Over-refunded value", order_recon.loc[order_recon["classification"] == "Over-Refunded", "refund_gap"].sum()),
    ("Under-refunded value", -order_recon.loc[order_recon["classification"] == "Under-Refunded", "refund_gap"].sum()),
    ("Returned but not refunded value", order_recon.loc[order_recon["classification"] == "Returned - Not Refunded", "expected_refund"].sum()),
    ("Refunds without a valid return", order_recon.loc[order_recon["classification"] == "Refund Without Valid Return", "refund_paid"].sum()),
    ("Orphan refunds value", refunds.loc[refunds["order_id"].notna() & ~refunds["order_found"], "refund_amount"].sum()),
    ("Exception records (Error)", int((exceptions["severity"] == "Error").sum())),
    ("Exception records (Warning)", int((exceptions["severity"] == "Warning").sum())),
    ("Duplicates removed", int(dup_summary[["exact_duplicates_removed", "business_key_duplicates_removed"]].sum().sum())),
    ("Validation checks passed", f"{(validation['status'] == 'PASS').sum() + (reconciliation['status'] == 'PASS').sum()} of {len(validation) + len(reconciliation)}"),
], columns=["kpi", "value"])
kpis["value"] = kpis["value"].apply(lambda v: round(float(v), 2) if isinstance(v, (int, float, np.number)) else v)

by_class = (order_recon.groupby("classification")
            .agg(orders=("order_id", "count"), return_qty=("return_qty", "sum"),
                 expected_refund=("expected_refund", "sum"), refund_paid=("refund_paid", "sum"),
                 refund_gap=("refund_gap", "sum"))
            .round(2).sort_values("orders", ascending=False).reset_index())

def rate_table(group_col):
    sold = sold_by_line.groupby(group_col, dropna=False)["quantity"].sum().rename("units_sold")
    ret = matched.groupby(group_col, dropna=False).agg(returns=("return_id", "nunique"),
                                                      units_returned=("return_quantity", "sum"),
                                                      return_value=("return_value", "sum"))
    out = ret.join(sold, how="outer").fillna(0)
    out["return_rate_pct"] = (out["units_returned"] / out["units_sold"].replace(0, np.nan) * 100).round(1)
    return out.round(2).sort_values("return_value", ascending=False).reset_index()

by_category = rate_table("category")
by_product_area = rate_table("product_area")
by_style = rate_table("style_code")
top_styles = (by_style[by_style["units_sold"] >= MIN_UNITS_FOR_STYLE_RANK]
              .merge(products[["style_code", "style_description", "category"]], on="style_code", how="left")
              .sort_values("return_rate_pct", ascending=False).head(20))
top_styles["style_class"] = np.where(top_styles["return_rate_pct"] >= by_style["return_rate_pct"].quantile(0.9),
                                     "High Return Style", "Watch")

by_reason = (return_lines.groupby(["reason_group", "return_reason"])
             .agg(returns=("return_id", "nunique"), units=("return_quantity", "sum"), value=("return_value", "sum"))
             .round(2).sort_values("value", ascending=False).reset_index())
by_channel = (return_lines.groupby(["return_channel", "sales_channel"], dropna=False)
              .agg(returns=("return_id", "nunique"), units=("return_quantity", "sum"), value=("return_value", "sum"))
              .round(2).reset_index())
by_speed = return_lines.groupby("return_speed_band", dropna=False).agg(returns=("return_id", "nunique")).reset_index()

refund_months = refunds.merge(calendar[["calendar_date", "year_month"]], left_on="refund_date",
                              right_on="calendar_date", how="left", validate="many_to_one")
monthly = (return_lines.groupby("year_month").agg(returns=("return_id", "nunique"), units_returned=("return_quantity", "sum"),
                                                  return_value=("return_value", "sum"))
           .join(refund_months[refund_months["refund_status_group"].eq("Paid") & refund_months["currency"].eq(BASE_CURRENCY)]
                 .groupby("year_month")["refund_amount"].sum().rename("refunds_paid"), how="outer")
           .fillna(0).round(2).reset_index())

dq_issues = pd.DataFrame(decision_log)
dq_issues = dq_issues[dq_issues["rows_affected"] > 0].reset_index(drop=True)
profile_after = pd.concat([profile(df, t, "after") for t, df in clean.items()], ignore_index=True)
print(kpis.to_string(index=False))

print("STEP 14 COMPLETED - Build the exception report and management summary")

# ## STEP 15: Export
# Everything goes to a new folder `output/run_<date_time>`. The raw input files are not changed.
# Large row-level tables are saved as CSV (fast, no Excel row limit); summaries are saved in Excel.

CLEAN_PATH.mkdir(parents=True, exist_ok=True)


def write_excel(path, sheets):
    """Write several tables to one Excel file, with frozen headers and readable column widths."""
    with pd.ExcelWriter(path, engine="openpyxl") as xl:
        for name, df in sheets.items():
            df.to_excel(xl, sheet_name=name[:31], index=False)
            ws = xl.sheets[name[:31]]
            ws.freeze_panes = "A2"
            for i, col in enumerate(df.columns, start=1):
                width = max([len(str(col))] + [len(str(v)) for v in df[col].head(200)])
                ws.column_dimensions[ws.cell(1, i).column_letter].width = min(max(width + 2, 10), 60)


write_excel(OUTPUT_PATH / "01_data_quality_assessment.xlsx", {
    "Overview": raw_overview.merge(dup_summary[["table", "exact_duplicates_removed", "business_key_duplicates_removed",
                                                "rows_out"]], on="table"),
    "Issues and Handling": dq_issues,
    "ID Rules": id_rules,
    "Date Rules": date_rules,
    "Date Formats Found": date_formats,
    "Date Quality": date_quality,
    "Profile Before": profile_before,
    "Profile After": profile_after,
})

# The FULL exception list (every row) is saved as CSV: no row limit, very little memory.
exceptions.to_csv(OUTPUT_PATH / "02_exception_report.csv", index=False)

# The Excel version holds the summary + up to 500 example rows per exception type.
# (Writing all ~250,000 rows into Excel runs out of memory on a normal laptop.)
SAMPLE_ROWS_PER_TYPE = 500
exception_samples = exceptions.groupby("exception_type", sort=False).head(SAMPLE_ROWS_PER_TYPE)
exc_sheets = {
    "Summary": exception_summary,
    "Counts by Table": exceptions.pivot_table(index="exception_type", columns="source_table",
                                              values="severity", aggfunc="count", fill_value=0).reset_index(),
    "Examples (500 per type)": exception_samples,
    "Read Me": pd.DataFrame({"note": [
        f"Total exception rows: {len(exceptions):,}",
        f"This file shows up to {SAMPLE_ROWS_PER_TYPE} example rows per exception type.",
        "The full list of every exception row is in 02_exception_report.csv (open in Excel, filter by exception_type).",
    ]}),
}
write_excel(OUTPUT_PATH / "02_exception_report.xlsx", exc_sheets)

return_lines.to_csv(OUTPUT_PATH / "03_consolidated_return_lines.csv", index=False)
order_recon.to_csv(OUTPUT_PATH / "03_order_return_vs_refund.csv", index=False)
for t, df in clean.items():
    df.to_csv(CLEAN_PATH / f"{t}_clean.csv", index=False)

write_excel(OUTPUT_PATH / "04_reconciliation.xlsx", {
    "Source to Output": reconciliation,
    "Filled or Derived Values": ledger_df,
    "Validation Checks": validation,
})

write_excel(OUTPUT_PATH / "05_management_summary.xlsx", {
    "Headline KPIs": kpis,
    "Returns vs Refunds": by_class,
    "Monthly Trend": monthly,
    "By Category": by_category,
    "By Product Area": by_product_area,
    "Top Return Styles": top_styles,
    "By Reason": by_reason,
    "By Channel": by_channel,
    "Return Speed": by_speed,
    "Exceptions Summary": exception_summary,
    "Validation": validation[["check", "difference", "status"]],
})

print("Files written to:", OUTPUT_PATH)
for f in sorted(OUTPUT_PATH.rglob("*.*")):
    print(f"  {f.relative_to(OUTPUT_PATH)}  ({f.stat().st_size / 1024:,.0f} KB)")

print("STEP 15 COMPLETED - Export")

# ## STEP 16: Run summary
# A short printout to read before sharing the results.

print("RUN SUMMARY", RUN_ID)
print("-" * 60)
print(dup_summary.to_string(index=False))
print("\nExceptions by severity:")
print(exceptions["severity"].value_counts().to_string())
print("\nReturns vs refunds classification:")
print(by_class[["classification", "orders", "refund_gap"]].to_string(index=False))
failed = (reconciliation["status"] == "FAIL").sum() + (validation["status"] == "FAIL").sum()
print("\nReconciliation and validation:", "ALL PASSED" if failed == 0 else f"{failed} CHECK(S) FAILED")

print("STEP 16 COMPLETED - Run summary")
