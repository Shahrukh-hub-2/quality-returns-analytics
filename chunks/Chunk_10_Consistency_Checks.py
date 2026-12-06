# ============================================================================
# CHUNK 10 of 12 - CONSISTENCY CHECKS
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 11.
# WHAT IT DOES: Finds orphan returns/refunds, style mismatches, malformed IDs, value mismatches, other currencies. Rows are kept, listed as exceptions.
# YOU WILL SEE: Number of exceptions so far, plus a note if any status value is new.
# ============================================================================

# ## STEP 10: Consistency checks
# Records that cannot be matched or do not make sense are **kept** and listed in the exception report.

order_lines = orders.dropna(subset=["order_id", "style_code"])
known_orders = set(orders["order_id"].dropna())
known_lines = set(zip(order_lines["order_id"], order_lines["style_code"]))
known_styles = set(products["style_code"].dropna())

# ---- keys ----
for df, table, cols, id_col in [(returns, "returns", ["return_id", "order_id", "style_code"], "return_id"),
                                (orders, "orders", ["order_id", "style_code", "customer_id"], "order_id"),
                                (products, "products", ["style_code", "supplier_id"], "style_code"),
                                (refunds, "refunds", ["refund_id", "order_id"], "refund_id")]:
    for col in cols:
        mask = df[f"{col}_malformed"]
        add_exceptions(df[mask], table, "MALFORMED_KEY", "Error", "Kept as received",
                       "ID does not fit the expected pattern even after cleaning", id_col,
                       f"{col}: " + df.loc[mask, col].astype(str))
for df, table, col, id_col in [(returns, "returns", "order_id", "return_id"), (refunds, "refunds", "order_id", "refund_id"),
                               (orders, "orders", "order_id", "order_id"), (orders, "orders", "style_code", "order_id")]:
    mask = df[col].isna()
    add_exceptions(df[mask], table, f"MISSING_{col.upper()}", "Error", "Kept, cannot be joined",
                   f"{col} is blank", id_col)

# ---- returns: match status to orders and product master ----
line_key = list(zip(returns["order_id"], returns["style_code"]))
returns["match_status"] = np.select(
    [returns["order_id"].isna(),
     ~returns["order_id"].isin(known_orders),
     returns["style_code"].isna(),
     ~pd.Series([k in known_lines for k in line_key], index=returns.index)],
    ["Missing Order ID", "Orphan Order", "Missing Style", "Style Not On Order"], "Matched")
for status, exc, expl in [("Orphan Order", "ORPHAN_RETURN", "Return points to an order_id that is not in the orders file"),
                          ("Style Not On Order", "RETURN_STYLE_NOT_ON_ORDER", "Order exists but has no line for this style")]:
    mask = returns["match_status"] == status
    add_exceptions(returns[mask], "returns", exc, "Error", "Kept; valued at reported unit value", expl, "return_id",
                   "style " + returns.loc[mask, "style_code"].fillna("(blank)"))
    log_decision("returns", "matching", status, mask.sum(), "kept, valued at reported_unit_value, sent to exceptions")
mask = returns["style_code"].notna() & ~returns["style_code"].isin(known_styles)
add_exceptions(returns[mask], "returns", "STYLE_NOT_IN_PRODUCT_MASTER", "Warning", "Kept; product details blank",
               "Style code is not in the product master", "return_id", "style " + returns.loc[mask, "style_code"])

# ---- refunds: orphan orders ----
refunds["order_found"] = refunds["order_id"].isin(known_orders)
mask = refunds["order_id"].notna() & ~refunds["order_found"]
add_exceptions(refunds[mask], "refunds", "ORPHAN_REFUND", "Error", "Kept; reported separately",
               "Refund points to an order_id that is not in the orders file", "refund_id")
log_decision("refunds", "matching", "orphan refunds", mask.sum(), "kept, shown as 'Orphan Order' class")

# ---- other checks ----
mask = (orders["sales_value"] - (orders["quantity"] * orders["unit_price"]).round(2)).abs() > MONEY_TOLERANCE
add_exceptions(orders[mask], "orders", "SALES_VALUE_MISMATCH", "Warning", "Kept source sales_value",
               "sales_value is not quantity x unit_price", "order_id")
add_exceptions(orders[orders["quantity"].le(0)], "orders", "NON_POSITIVE_QUANTITY", "Warning", "Kept, flagged",
               "Order quantity is zero or negative", "order_id")
add_exceptions(returns[returns["return_quantity"].le(0)], "returns", "NON_POSITIVE_RETURN_QTY", "Warning",
               "Kept, flagged", "Return quantity is zero or negative", "return_id")
add_exceptions(refunds[refunds["refund_amount"].le(0)], "refunds", "NON_POSITIVE_REFUND", "Warning",
               "Kept, flagged", "Refund amount is zero or negative", "refund_id")
mask = refunds["currency"].ne(BASE_CURRENCY) | refunds["currency"].isna()
add_exceptions(refunds[mask], "refunds", "NON_BASE_CURRENCY", "Warning",
               f"Kept; not compared with {BASE_CURRENCY} return values",
               f"Refund is not in {BASE_CURRENCY} and no exchange rate is provided", "refund_id",
               "currency " + refunds.loc[mask, "currency"].fillna("(blank)"))

# order header conflicts: one order with different dates / customers on different lines
for col in ["order_date", "customer_id"]:
    n = orders.groupby("order_id")[col].transform("nunique")
    add_exceptions(orders[n > 1], "orders", f"ORDER_{col.upper()}_CONFLICT", "Warning", "Kept, first value used at order level",
                   f"Lines of the same order have different {col}", "order_id")

# status values not in the business rules (useful when fresh data brings new values)
returns["return_status_group"] = returns["return_status"].map(RETURN_STATUS_GROUP).fillna("Unknown")
refunds["refund_status_group"] = refunds["refund_status"].map(REFUND_STATUS_GROUP).fillna("Unknown")
returns["reason_group"] = returns["return_reason"].map(REASON_GROUP).fillna("Other")
for name, s, rules in [("return_status", returns["return_status"], RETURN_STATUS_GROUP),
                       ("refund_status", refunds["refund_status"], REFUND_STATUS_GROUP),
                       ("return_reason", returns["return_reason"], REASON_GROUP)]:
    s = s[~s.isin(rules.keys())]
    if len(s):
        print(f"Note: {name} values not in the business rules (add them in STEP 1):", sorted(s.dropna().unique()))

print("Consistency checks done. Exceptions so far:", sum(len(f) for f in exception_frames))

print("STEP 10 COMPLETED - Consistency checks")
