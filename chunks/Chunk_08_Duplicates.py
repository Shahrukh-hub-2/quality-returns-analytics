# ============================================================================
# CHUNK 08 of 12 - DUPLICATES
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 09.
# WHAT IT DOES: Removes exact copies, merges business-key duplicates into the most complete row, flags possible duplicates.
# YOU WILL SEE: Rows in, exact duplicates removed, business-key duplicates removed, rows out, per file.
# ============================================================================

# ## STEP 8: Duplicates
# Done **after** cleaning, because `ord00012` and `ORD00012` are the same record once cleaned.
#
# | Table | Business key (one row should mean) | Rule |
# |---|---|---|
# | returns | `return_id` (one return) | exact copy removed; same ID with different values: keep most complete |
# | orders | `order_id + style_code` (one order line) | same |
# | products | `style_code` (one style) | same; must be unique or the join would double returns |
# | refunds | `refund_id` (one refund) | same |
# | calendar | `calendar_date` (one day) | same |
#
# **Not duplicates:** several returns or refunds on the same order. Those are normal (one-to-many).
# **Possible duplicates:** different IDs with identical details are kept but flagged for review.

removed = {}
returns, *removed["returns"] = remove_duplicates(returns, "returns", GRAIN["returns"], "return_id",
                                                 ["return_quantity"])
orders, *removed["orders"] = remove_duplicates(orders, "orders", GRAIN["orders"], "order_id",
                                               ["quantity", "sales_value"])
products, *removed["products"] = remove_duplicates(products, "products", GRAIN["products"], "style_code")
refunds, *removed["refunds"] = remove_duplicates(refunds, "refunds", GRAIN["refunds"], "refund_id",
                                                 ["refund_amount"])
calendar, *removed["calendar"] = remove_duplicates(calendar, "calendar", GRAIN["calendar"], "calendar_date")

# dates filled in from a duplicate copy: update their quality label
for df, col in [(returns, "return_date"), (orders, "order_date"), (refunds, "refund_date")]:
    df.loc[df[col].notna() & df[f"{col}_quality"].isin(["Missing", "Invalid"]), f"{col}_quality"] = "Filled From Duplicate"

returns = flag_possible_duplicates(returns, "returns",
                                   ["order_id", "style_code", "return_date", "return_quantity", "return_reason"],
                                   "return_id")
refunds = flag_possible_duplicates(refunds, "refunds",
                                   ["order_id", "refund_date", "refund_amount", "refund_method"], "refund_id")

dup_summary = pd.DataFrame([{"table": t, "rows_in": len(raw[t]),
                             "exact_duplicates_removed": len(r[0]), "business_key_duplicates_removed": len(r[1]),
                             "rows_out": len(raw[t]) - len(r[0]) - len(r[1])} for t, r in removed.items()])
print(dup_summary.to_string(index=False))

print("STEP 8 COMPLETED - Duplicates")
