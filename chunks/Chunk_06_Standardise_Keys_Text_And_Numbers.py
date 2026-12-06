# ============================================================================
# CHUNK 06 of 12 - STANDARDISE KEYS, TEXT AND NUMBERS
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 07.
# WHAT IT DOES: Makes IDs match across files (ORD + 8 digits etc.), fixes text casing, turns number text into numbers.
# YOU WILL SEE: A table of ID rules: prefix, digits, how many were reformatted, how many still look wrong.
# ============================================================================

# ## STEP 5: Standardise keys
# The ID format is **learned from the data** (e.g. `ORD` + 8 digits), not typed in, so fresh files work too.
# Order IDs use the format learned from the orders file, so returns and refunds match it exactly.
# IDs that still do not fit the pattern afterwards are flagged as malformed (kept, not deleted).

id_rules = []

def standardise(df, table, col, fmt_from):
    prefix, width = learn_id_format(fmt_from)
    before = df[col].copy()
    df[col], malformed = standardise_id(df[col], prefix, width)
    df[f"{col}_malformed"] = malformed
    changed = before.notna() & (before != df[col])
    id_rules.append({"table": table, "column": col, "prefix": prefix, "digits": width,
                     "values_reformatted": int(changed.sum()), "still_malformed": int(malformed.sum())})
    log_decision(table, "keys", f"{col}: reformatted to {prefix} + {width} digits", changed.sum(),
                 "standardised (upper case, symbols removed, prefix and zero-padding added)")
    if malformed.any():
        log_decision(table, "keys", f"{col}: does not fit {prefix} + {width} digits", malformed.sum(),
                     "kept as is, flagged, sent to exceptions")
    return df

order_id_source = orders["order_id"]           # orders file defines the order ID format
style_source = products["style_code"]          # product master defines the style format

returns = standardise(returns, "returns", "return_id", returns["return_id"])
returns = standardise(returns, "returns", "order_id", order_id_source)
returns = standardise(returns, "returns", "style_code", style_source)
orders = standardise(orders, "orders", "order_id", order_id_source)
orders = standardise(orders, "orders", "style_code", style_source)
orders = standardise(orders, "orders", "customer_id", orders["customer_id"])
products = standardise(products, "products", "style_code", style_source)
products = standardise(products, "products", "supplier_id", products["supplier_id"])
refunds = standardise(refunds, "refunds", "refund_id", refunds["refund_id"])
refunds = standardise(refunds, "refunds", "order_id", order_id_source)

id_rules = pd.DataFrame(id_rules)
print(id_rules.to_string(index=False))

print("STEP 5 COMPLETED - Standardise keys")

# ## STEP 6: Standardise text and numbers
# - Text: trimmed and consistent casing (fixes `WOMENSWEAR` vs `womenswear`).
# - Numbers: currency signs and commas removed. Text that is still not a number is flagged.

for col in ["return_reason", "return_status", "return_channel"]:
    returns[col] = clean_text(returns[col])
for col in ["sales_channel", "order_status"]:
    orders[col] = clean_text(orders[col])
for col in ["style_description", "category", "product_area"]:
    before = products[col].copy()
    products[col] = clean_text(products[col])
    log_decision("products", "text", f"{col}: casing/spaces fixed", (before.notna() & (before != products[col])).sum(),
                 "standardised to Title Case")
products["active_flag"] = clean_text(products["active_flag"], "upper").replace(
    {"YES": "Y", "TRUE": "Y", "1": "Y", "NO": "N", "FALSE": "N", "0": "N"})
for col in ["refund_status", "refund_method"]:
    refunds[col] = clean_text(refunds[col])
refunds["currency"] = clean_text(refunds["currency"], "upper")

number_columns = {
    "returns": (returns, ["return_quantity", "reported_unit_value"], "return_id"),
    "orders": (orders, ["quantity", "unit_price", "sales_value"], "order_id"),
    "products": (products, ["standard_unit_cost"], "style_code"),
    "refunds": (refunds, ["refund_amount"], "refund_id"),
}
for table, (df, cols, id_col) in number_columns.items():
    for col in cols:
        df[col], unreadable = parse_number(df[col])
        add_exceptions(df[unreadable], table, "INVALID_NUMBER", "Error", "Kept row, value left blank",
                       "A number column holds text that is not a number", id_col, f"{col} not a number")
        if unreadable.any():
            log_decision(table, "numbers", f"{col}: not a number", unreadable.sum(), "value left blank, flagged")
for col in ["year", "month_number", "week_number"]:
    calendar[col] = pd.to_numeric(calendar[col], errors="coerce").astype("Int64")
print("Text and numbers standardised")

print("STEP 6 COMPLETED - Standardise text and numbers")
