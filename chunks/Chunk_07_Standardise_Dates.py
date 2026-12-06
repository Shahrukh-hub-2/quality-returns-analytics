# ============================================================================
# CHUNK 07 of 12 - STANDARDISE DATES
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 08.
# WHAT IT DOES: Learns day-first or month-first per separator from the data, converts every date, keeps the original text.
# YOU WILL SEE: The learned rules (/ = DD/MM, - = MM-DD in your files) and a count of Valid / Ambiguous / Missing / Out Of Range dates.
# ============================================================================

# ## STEP 7: Standardise dates (mixed formats)
# The files mix formats such as `29/01/2026`, `03-22-2026`, `24-Nov-2025` and `2023-12-18`.
# Converting everything with one setting breaks: `dayfirst=True` reads `03-22-2026` as invalid.
#
# How this step works:
# 1. **Learn the rule from the data.** For each separator (`/`, `-`, `.`), if the first number is ever
#    above 12 the file writes the day first; if the second number is above 12, the month comes first.
# 2. **Read each value with the format it matches.** Each value gets a `_format` column.
# 3. **Label quality:** `Valid`, `Ambiguous` (e.g. `03-04-2026`, read with the learned rule and flagged),
#    `Invalid` (e.g. `31/02/2026`), `Missing` or `Out Of Range` (outside the calendar file).
# 4. The original text is kept in `_raw`, so nothing is lost.

calendar_rules = learn_date_rule([calendar["calendar_date"]])
calendar = apply_dates(calendar, "calendar", "calendar_date", calendar_rules)
cal_range = (calendar["calendar_date"].min(), calendar["calendar_date"].max())

date_columns = [("returns", returns, "return_date"), ("orders", orders, "order_date"),
                ("refunds", refunds, "refund_date"), ("products", products, "launch_date")]
all_date_text = [d[c].copy() for _, d, c in date_columns]   # raw text of every date column, before converting
date_rules = []
for table, df, col in date_columns:
    rules = learn_date_rule([df[col]])
    if (rules["evidence_day_first"] + rules["evidence_month_first"]).sum() == 0:   # no evidence in this file
        rules = learn_date_rule(all_date_text)                                     # use all files together
    rng = None if table == "products" else cal_range   # launch dates may be older than the calendar
    apply_dates(df, table, col, rules, rng)
    date_rules.append(rules.assign(table=table, column=col))
date_rules = pd.concat(date_rules, ignore_index=True)[["table", "column", "separator", "values_seen",
                                                       "evidence_day_first", "evidence_month_first", "reading"]]

date_quality = pd.concat([
    df[f"{col}_quality"].value_counts().rename_axis("quality").rename("rows").reset_index().assign(table=table, column=col)
    for table, df, col in date_columns + [("calendar", calendar, "calendar_date")]
], ignore_index=True)[["table", "column", "quality", "rows"]]
date_formats = pd.concat([
    df[f"{col}_format"].fillna("(no match)").value_counts().rename_axis("format").rename("rows").reset_index().assign(table=table, column=col)
    for table, df, col in date_columns
], ignore_index=True)[["table", "column", "format", "rows"]]

print("Learned day/month rules:\n", date_rules.to_string(index=False))
print("\nDate quality:\n", date_quality.pivot_table(index=["table", "column"], columns="quality",
                                                   values="rows", fill_value=0).to_string())

print("STEP 7 COMPLETED - Standardise dates (mixed formats)")
