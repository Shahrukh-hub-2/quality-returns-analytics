# ============================================================================
# CHUNK 09 of 12 - MISSING VALUES
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 10.
# WHAT IT DOES: Fills blanks from another source where it is safe (qty x price, same order, order line), labels the rest, never deletes.
# YOU WILL SEE: 'Missing value rules applied'.
# ============================================================================

# ## STEP 9: Missing values: recover from another source where possible
# A blank is **not** deleted and **not** replaced with 0. For each column we decide:
#
# | Column | Rule |
# |---|---|
# | orders `sales_value` / `unit_price` / `quantity` | work out from the other two (`qty × price`), flagged |
# | orders `customer_id`, `sales_channel`, `order_date` | copy from another line of the **same order**, flagged |
# | returns `style_code` | take from the order if the order has **one** line, or one line with the same price, flagged |
# | returns `return_reason` | labelled `Not Recorded` so it shows in reports |
# | refunds `refund_status` | labelled `Unknown` |
# | returns `return_quantity`, refunds `refund_amount` | **cannot** be recovered: kept, flagged, left out of totals |
#
# Every recovered value has a `_source` / flag column, and is listed in the exception report as `Info`.

# ---- 9a. orders: work out price / quantity / value from the other two ----
derive = orders["sales_value"].isna() & orders["quantity"].notna() & orders["unit_price"].notna()
orders.loc[derive, "sales_value"] = (orders.loc[derive, "quantity"] * orders.loc[derive, "unit_price"]).round(2)
add_ledger("orders", "sales_value", "worked out as quantity x unit_price", derive.sum(), orders.loc[derive, "sales_value"].sum())
add_exceptions(orders[derive], "orders", "SALES_VALUE_DERIVED", "Info", "Filled: quantity x unit_price",
               "Sales value was blank and was worked out", "order_id")

derive = orders["unit_price"].isna() & orders["quantity"].gt(0) & orders["sales_value"].notna()
orders.loc[derive, "unit_price"] = (orders.loc[derive, "sales_value"] / orders.loc[derive, "quantity"]).round(2)
orders["flag_unit_price_derived"] = derive
add_exceptions(orders[derive], "orders", "UNIT_PRICE_DERIVED", "Info", "Filled: sales_value / quantity",
               "Unit price was blank and was worked out", "order_id")
log_decision("orders", "missing values", "unit_price blank", derive.sum(), "worked out as sales_value / quantity")

calc_qty = orders["sales_value"] / orders["unit_price"]
derive = orders["quantity"].isna() & orders["unit_price"].gt(0) & orders["sales_value"].notna() \
         & (calc_qty - calc_qty.round()).abs().lt(0.01)
orders.loc[derive, "quantity"] = calc_qty[derive].round()
orders["flag_quantity_derived"] = derive
add_ledger("orders", "quantity", "worked out as sales_value / unit_price", derive.sum(), orders.loc[derive, "quantity"].sum())
add_exceptions(orders[derive], "orders", "QUANTITY_DERIVED", "Info", "Filled: sales_value / unit_price",
               "Quantity was blank and was worked out", "order_id")
log_decision("orders", "missing values", "quantity blank", derive.sum(), "worked out as sales_value / unit_price")

# ---- 9b. orders: copy order-level details from another line of the same order ----
orders["order_date_source"] = np.where(orders["order_date"].notna(), "Source", pd.NA)
for col in ["customer_id", "sales_channel", "order_date"]:
    same_order = orders.groupby("order_id")[col].transform("first")
    fill = orders[col].isna() & same_order.notna() & orders["order_id"].notna()
    orders.loc[fill, col] = same_order[fill]
    orders[f"flag_{col}_from_other_line"] = fill
    add_exceptions(orders[fill], "orders", f"{col.upper()}_FROM_SAME_ORDER", "Info",
                   "Filled from another line of the same order", f"{col} was blank, copied from the same order",
                   "order_id")
    log_decision("orders", "missing values", f"{col} blank", fill.sum(), "copied from another line of the same order")
orders.loc[orders["flag_order_date_from_other_line"], "order_date_quality"] = "Filled From Same Order"

# ---- 9c. returns: recover a blank style code from the order ----
returns["style_source"] = np.where(returns["style_code"].notna(), "Source", pd.NA)
need = returns[returns["style_code"].isna() & returns["order_id"].notna()][["return_id", "order_id", "reported_unit_value"]]
cand = need.merge(orders.loc[orders["style_code"].notna(), ["order_id", "style_code", "unit_price"]], on="order_id")
lines_per_order = cand.groupby("return_id")["style_code"].transform("nunique")
single = cand[lines_per_order == 1].drop_duplicates("return_id").assign(how="Recovered: only line on order")
price_hit = cand[(lines_per_order > 1) & (cand["reported_unit_value"] - cand["unit_price"]).abs().le(MONEY_TOLERANCE)]
price_hit = price_hit[price_hit.groupby("return_id")["style_code"].transform("nunique") == 1] \
    .drop_duplicates("return_id").assign(how="Recovered: price matches one line")
recovered = pd.concat([single, price_hit]).set_index("return_id")
fill = returns["return_id"].isin(recovered.index) & returns["style_code"].isna()
returns.loc[fill, "style_code"] = returns.loc[fill, "return_id"].map(recovered["style_code"])
returns.loc[fill, "style_source"] = returns.loc[fill, "return_id"].map(recovered["how"])
add_exceptions(returns[fill], "returns", "STYLE_RECOVERED_FROM_ORDER", "Info", "Filled from orders",
               "Style code was blank; recovered from the order line", "return_id", returns.loc[fill, "style_source"])
log_decision("returns", "missing values", "style_code blank, recovered from order", fill.sum(),
             "filled from the only / price-matching order line, flagged")

still = returns["style_code"].isna()
add_exceptions(returns[still], "returns", "MISSING_STYLE_CODE", "Error", "Kept, cannot join to order line or product",
               "Style code is blank and could not be recovered", "return_id")
log_decision("returns", "missing values", "style_code blank, not recoverable", still.sum(),
             "kept, counted at order level only")

# ---- 9d. labels for reporting fields ----
returns["return_reason"] = returns["return_reason"].fillna("Not Recorded")
refunds["refund_status"] = refunds["refund_status"].fillna("Unknown")
log_decision("returns", "missing values", "return_reason blank", (returns["return_reason"] == "Not Recorded").sum(),
             "labelled 'Not Recorded'")
log_decision("refunds", "missing values", "refund_status blank", (refunds["refund_status"] == "Unknown").sum(),
             "labelled 'Unknown' (not counted as paid)")

# ---- 9e. values that cannot be recovered ----
missing_rules = [
    (returns, "returns", "return_quantity", "return_id", "MISSING_RETURN_QUANTITY", "Error"),
    (returns, "returns", "return_date", "return_id", "MISSING_OR_INVALID_RETURN_DATE", "Warning"),
    (refunds, "refunds", "refund_amount", "refund_id", "MISSING_REFUND_AMOUNT", "Error"),
    (refunds, "refunds", "refund_date", "refund_id", "MISSING_OR_INVALID_REFUND_DATE", "Warning"),
    (orders, "orders", "quantity", "order_id", "MISSING_ORDER_QUANTITY", "Error"),
    (orders, "orders", "unit_price", "order_id", "MISSING_UNIT_PRICE", "Warning"),
    (orders, "orders", "order_date", "order_id", "MISSING_OR_INVALID_ORDER_DATE", "Warning"),
    (orders, "orders", "customer_id", "order_id", "MISSING_CUSTOMER_ID", "Warning"),
    (products, "products", "product_area", "style_code", "MISSING_PRODUCT_AREA", "Warning"),
    (products, "products", "supplier_id", "style_code", "MISSING_SUPPLIER_ID", "Warning"),
    (products, "products", "style_description", "style_code", "MISSING_STYLE_DESCRIPTION", "Warning"),
]
for df, table, col, id_col, exc, sev in missing_rules:
    mask = df[col].isna()
    detail = ("raw value: " + df[f"{col}_raw"].fillna("(blank)")) if f"{col}_raw" in df else f"{col} blank"
    add_exceptions(df[mask], table, exc, sev, "Kept, flagged; left out of totals that need this value",
                   f"{col} is blank or unreadable and cannot be recovered", id_col, detail[mask] if isinstance(detail, pd.Series) else detail)
    log_decision(table, "missing values", f"{col} blank (not recoverable)", mask.sum(), "kept, flagged")
print("Missing value rules applied")

print("STEP 9 COMPLETED - Missing values: recover from another source where possible")
