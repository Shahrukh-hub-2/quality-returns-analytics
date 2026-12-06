# ============================================================================
# CHUNK 11 of 12 - JOINS AND RETURNS VS REFUNDS
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 12.
# WHAT IT DOES: Joins returns to order lines, products and calendar (checked for extra rows), adds calculated fields, then compares returns and refunds per order and classifies each order.
# YOU WILL SEE: Match status counts and the classification counts.
# ============================================================================

# ## STEP 11: Join returns -> order lines -> product master -> calendar
# - Returns join to orders on **order_id + style_code** (both files are unique at that level after STEP 8).
# - `validate="many_to_one"` makes pandas **stop** if a join would multiply rows.
# - Left joins keep every return, matched or not. The row count is checked after every join.

order_cols = ["order_id", "style_code", "customer_id", "order_date", "quantity", "unit_price",
              "sales_value", "sales_channel", "order_status"]
product_cols = ["style_code", "style_description", "category", "product_area", "supplier_id",
                "standard_unit_cost", "active_flag"]
calendar_cols = ["calendar_date", "year", "month_name", "quarter", "week_number", "year_month",
                 "period_key", "financial_year", "is_weekend"]

n_returns = len(returns)
return_lines = returns.merge(order_lines[order_cols], on=["order_id", "style_code"], how="left",
                             validate="many_to_one")
assert len(return_lines) == n_returns, "Row multiplication: returns -> orders"
return_lines = return_lines.merge(products.dropna(subset=["style_code"])[product_cols], on="style_code",
                                  how="left", validate="many_to_one")
assert len(return_lines) == n_returns, "Row multiplication: returns -> products"
return_lines = return_lines.merge(calendar[calendar_cols], left_on="return_date", right_on="calendar_date",
                                  how="left", validate="many_to_one").drop(columns="calendar_date")
assert len(return_lines) == n_returns, "Row multiplication: returns -> calendar"

# ---- calculated fields ----
return_lines["unit_value_used"] = return_lines["unit_price"].fillna(return_lines["reported_unit_value"])
return_lines["value_source"] = np.select(
    [return_lines["unit_price"].notna(), return_lines["reported_unit_value"].notna()],
    ["Order Unit Price", "Reported Unit Value"], "Not Priced")
return_lines["return_value"] = (return_lines["return_quantity"] * return_lines["unit_value_used"]).round(2)
return_lines["return_cost_value"] = (return_lines["return_quantity"] * return_lines["standard_unit_cost"]).round(2)
return_lines["is_refundable"] = return_lines["return_status_group"] != "Rejected"
return_lines["refundable_return_value"] = return_lines["return_value"].where(return_lines["is_refundable"], 0)
return_lines["price_variance"] = (return_lines["reported_unit_value"] - return_lines["unit_price"]).round(2)
return_lines["days_to_return"] = (return_lines["return_date"] - return_lines["order_date"]).dt.days
return_lines["return_speed_band"] = pd.cut(return_lines["days_to_return"], [-np.inf, -1, 7, 14, 30, 60, np.inf],
                                           labels=["Before Order Date", "0-7 Days", "8-14 Days", "15-30 Days",
                                                   "31-60 Days", "Over 60 Days"]).astype("object")
line_total = return_lines.groupby(["order_id", "style_code"])["return_quantity"].transform("sum")
return_lines["line_return_rate_pct"] = (line_total / return_lines["quantity"] * 100).round(1)
return_lines["flag_over_returned"] = line_total > return_lines["quantity"]
return_lines["flag_price_mismatch"] = return_lines["price_variance"].abs() > MONEY_TOLERANCE
return_lines["flag_return_before_order"] = return_lines["days_to_return"] < 0

for flag, exc, expl in [
    ("flag_over_returned", "OVER_RETURNED_LINE", "Total returned quantity on the order line is more than was ordered"),
    ("flag_price_mismatch", "RETURN_PRICE_MISMATCH", "Reported unit value differs from the order unit price"),
    ("flag_return_before_order", "RETURN_BEFORE_ORDER", "Return date is before the order date"),
]:
    add_exceptions(return_lines[return_lines[flag]], "returns", exc, "Warning", "Kept, flagged", expl, "return_id")
    log_decision("returns", "checks", expl, return_lines[flag].sum(), "kept, flagged")

print("Return lines:", f"{len(return_lines):,}", "| match status:")
print(return_lines["match_status"].value_counts().to_string())

print("STEP 11 COMPLETED - Join returns -> order lines -> product master -> calendar")

# ## STEP 12: Returns vs refunds at ORDER level
# Refunds have **no style code**, so they can only be compared per order.
# Both sides are **summed to one row per order first**, then joined. An order with 3 returns and
# 2 refunds stays 1 row, not 6.
#
# **Business rules**
# - Expected refund = value of returns that are not rejected.
# - Only `Paid` refunds in GBP count as money refunded. Pending, failed and other currencies are shown separately.
#
# **Classification (checked in this order)**
#
# | Class | Meaning |
# |---|---|
# | Orphan Order | Order is not in the orders file |
# | No Return Or Refund | Order with no return and no refund (kept so return rates can be worked out) |
# | Other Currency - Not Compared | Order has a refund that is not in GBP (no exchange rate given) |
# | Matched | Paid refund equals expected refund (within 1p) |
# | Over-Refunded / Under-Refunded | Paid refund is more / less than expected |
# | Returned - Refund Pending | Valid return, refund only pending |
# | Returned - Not Refunded | Valid return, no refund at all |
# | Return Rejected - No Refund | Correctly not refunded |
# | Refund Without Valid Return | Money paid but no valid return recorded |
# | Return Not Priced | Return value could not be worked out |
# | Refund Not Completed | Only failed / unknown refunds, no return |

# ---- 12a. returns per order ----
ret_agg = (return_lines.dropna(subset=["order_id"]).groupby("order_id")
           .agg(return_count=("return_id", "nunique"),
                return_qty=("return_quantity", "sum"),
                return_value=("return_value", lambda s: s.sum(min_count=1)),
                expected_refund=("refundable_return_value", lambda s: s.sum(min_count=1)),
                refundable_returns=("is_refundable", "sum"),
                unpriced_returns=("return_value", lambda s: int(s.isna().sum())),
                first_return_date=("return_date", "min"))
           .reset_index())

# ---- 12b. refunds per order, split by status and currency ----
r = refunds.dropna(subset=["order_id"]).copy()
base = r["currency"].eq(BASE_CURRENCY)
for grp in ["Paid", "Pending", "Failed", "Unknown"]:
    r[f"refund_{grp.lower()}"] = r["refund_amount"].where(base & r["refund_status_group"].eq(grp), 0).fillna(0)
r["refund_other_currency"] = r["refund_amount"].where(~base, 0).fillna(0)
ref_agg = (r.groupby("order_id")
           .agg(refund_count=("refund_id", "nunique"),
                refund_amount_total=("refund_amount", "sum"),
                refund_paid=("refund_paid", "sum"), refund_pending=("refund_pending", "sum"),
                refund_failed=("refund_failed", "sum"), refund_unknown=("refund_unknown", "sum"),
                refund_other_currency=("refund_other_currency", "sum"),
                refunds_missing_amount=("refund_amount", lambda s: int(s.isna().sum())),
                currencies=("currency", lambda s: ", ".join(sorted(s.dropna().unique()))),
                last_refund_date=("refund_date", "max"))
           .reset_index())

# ---- 12c. orders per order ----
ord_agg = (orders.dropna(subset=["order_id"]).groupby("order_id")
           .agg(order_date=("order_date", "first"), customer_id=("customer_id", "first"),
                sales_channel=("sales_channel", "first"), order_lines=("style_code", "count"),
                order_qty=("quantity", "sum"), order_value=("sales_value", "sum"))
           .reset_index())

# ---- 12d. join (validated one-to-one / many-to-one) ----
# every order is kept (also orders with no return), plus orphan orders that only exist in returns/refunds
order_recon = ord_agg.merge(ret_agg, on="order_id", how="outer", validate="one_to_one")
order_recon = order_recon.merge(ref_agg, on="order_id", how="outer", validate="one_to_one")
assert order_recon["order_id"].is_unique, "Order-level table is not one row per order"

# ---- 12e. calculated fields ----
order_recon["order_found"] = order_recon["order_id"].isin(known_orders)
for c in ["return_count", "return_qty", "refund_count", "refund_paid", "refund_pending", "refund_failed",
          "refund_unknown", "refund_other_currency", "refund_amount_total"]:
    order_recon[c] = order_recon[c].fillna(0)
order_recon["refund_gap"] = (order_recon["refund_paid"] - order_recon["expected_refund"]).round(2)
order_recon["refund_pct_of_order"] = (order_recon["refund_paid"] / order_recon["order_value"] * 100).round(1)
order_recon["days_return_to_refund"] = (order_recon["last_refund_date"] - order_recon["first_return_date"]).dt.days
order_recon["flag_refund_exceeds_order"] = order_recon["refund_paid"] > order_recon["order_value"] + MONEY_TOLERANCE
order_recon["flag_other_currency"] = order_recon["refund_other_currency"] > 0

# ---- 12f. business classification ----
has_ret = order_recon["return_count"] > 0
expected = order_recon["expected_refund"]
paid = order_recon["refund_paid"]
gap = order_recon["refund_gap"]
order_recon["classification"] = np.select(
    [~order_recon["order_found"],
     ~has_ret & (order_recon["refund_count"] == 0),
     order_recon["flag_other_currency"],
     has_ret & expected.isna(),
     (expected > 0) & (paid > 0) & (gap.abs() <= MONEY_TOLERANCE),
     (expected > 0) & (paid > 0) & (gap > MONEY_TOLERANCE),
     (expected > 0) & (paid > 0) & (gap < -MONEY_TOLERANCE),
     (expected > 0) & (paid == 0) & (order_recon["refund_pending"] > 0),
     (expected > 0) & (paid == 0),
     has_ret & (expected == 0) & (paid == 0),
     (paid > 0)],
    ["Orphan Order", "No Return Or Refund", "Other Currency - Not Compared", "Return Not Priced", "Matched", "Over-Refunded", "Under-Refunded",
     "Returned - Refund Pending", "Returned - Not Refunded", "Return Rejected - No Refund",
     "Refund Without Valid Return"],
    "Refund Not Completed")

add_exceptions(order_recon[order_recon["flag_refund_exceeds_order"]].assign(source_row=pd.NA), "order level",
               "REFUND_EXCEEDS_ORDER_VALUE", "Warning", "Kept, flagged", "Paid refunds are more than the order value",
               "order_id")
for cls in ["Over-Refunded", "Refund Without Valid Return"]:
    rows = order_recon[order_recon["classification"] == cls].assign(source_row=pd.NA)
    add_exceptions(rows, "order level", cls.upper().replace(" ", "_").replace("-", "_"), "Warning",
                   "Kept, for business review", f"Order classified as '{cls}'", "order_id",
                   "gap " + rows["refund_gap"].round(2).astype(str))

print(order_recon["classification"].value_counts().to_string())

print("STEP 12 COMPLETED - Returns vs refunds at ORDER level")
