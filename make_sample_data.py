"""
make_sample_data.py
Creates FAKE sample data (5 CSV files) so anyone can run the pipeline.
Every value is randomly generated - it is not real company data.
The files are made messy on purpose (mixed date formats, untidy IDs,
duplicates, blanks), because cleaning that mess is what the pipeline shows.

Run:  python make_sample_data.py
Then: open Quality_Returns_Pipeline.ipynb and Run All.
"""
from pathlib import Path
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)
OUT = Path("data")
OUT.mkdir(exist_ok=True)

N_PRODUCTS, N_ORDERS, N_RETURNS, N_REFUNDS = 500, 6000, 4000, 3500
START, END = pd.Timestamp("2023-01-01"), pd.Timestamp("2026-11-30")


def pick(values, n, p=None):
    return rng.choice(values, size=n, p=p)


def messy_dates(dates, styles):
    """Write each date in one of several formats, like real exports do."""
    out = []
    for d, s in zip(dates, styles):
        if s == 0:
            out.append(d.strftime("%d/%m/%Y"))      # 24/01/2026
        elif s == 1:
            out.append(d.strftime("%m-%d-%Y"))      # 01-24-2026
        elif s == 2:
            out.append(d.strftime("%d-%b-%Y"))      # 24-Jan-2026
        else:
            out.append(d.strftime("%Y-%m-%d"))      # 2026-01-24
    return out


def random_dates(n, start=START, end=END):
    days = (end - start).days
    return [start + pd.Timedelta(days=int(x)) for x in rng.integers(0, days, n)]


def make_messy_ids(ids, share=0.03):
    """Make a few IDs untidy: lower case, extra spaces, dropped zeros."""
    ids = pd.Series(ids, dtype=object)
    idx = rng.choice(len(ids), int(len(ids) * share), replace=False)
    for i in idx:
        v = ids[i]
        kind = rng.integers(0, 3)
        if kind == 0:
            ids[i] = v.lower()
        elif kind == 1:
            ids[i] = f"  {v} "
        else:
            letters = "".join(c for c in v if c.isalpha())
            ids[i] = letters + str(int(v[len(letters):]))
    return ids


# ---------- 1. Product master ----------
styles = [f"ST{i:06d}" for i in range(1, N_PRODUCTS + 1)]
categories = {"Womenswear": "Womens Wovens", "Menswear": "Mens Tailoring", "Kidswear": "Kids Clothing",
              "Accessories": "Bags", "Home": "Home Textiles", "Sportswear": "Active"}
cat = pick(list(categories), N_PRODUCTS)
products = pd.DataFrame({
    "style_code": styles,
    "style_description": [f"Sample Item {i:05d}" for i in range(1, N_PRODUCTS + 1)],
    "category": [c.upper() if rng.random() < 0.02 else c for c in cat],   # a few in CAPS
    "product_area": [categories[c] for c in cat],
    "supplier_id": [f"SUP{x:04d}" for x in rng.integers(1, 200, N_PRODUCTS)],
    "launch_date": [d.strftime("%Y-%m-%d") for d in random_dates(N_PRODUCTS, pd.Timestamp("2021-01-01"), END)],
    "standard_unit_cost": rng.uniform(5, 80, N_PRODUCTS).round(2),
    "active_flag": pick(["Y", "N"], N_PRODUCTS, [0.88, 0.12]),
})

# ---------- 2. Orders (one row per order line) ----------
order_ids = [f"ORD{i:08d}" for i in range(1, N_ORDERS + 1)]
qty = rng.integers(1, 6, N_ORDERS)
price = rng.uniform(10, 200, N_ORDERS).round(2)
orders = pd.DataFrame({
    "order_id": order_ids,
    "customer_id": [f"C{x:07d}" for x in rng.integers(1, 3000, N_ORDERS)],
    "order_date": messy_dates(random_dates(N_ORDERS), rng.integers(0, 4, N_ORDERS)),
    "style_code": pick(styles, N_ORDERS),
    "quantity": qty.astype(float),
    "unit_price": price,
    "sales_value": (qty * price).round(2),
    "sales_channel": pick(["Online", "Store", "Marketplace", "Outlet"], N_ORDERS, [0.43, 0.32, 0.17, 0.08]),
    "order_status": pick(["Completed", "Partially Shipped", "Returned", "Cancelled"], N_ORDERS, [0.78, 0.08, 0.08, 0.06]),
})
orders.loc[rng.choice(N_ORDERS, 60, replace=False), "sales_value"] = np.nan   # blanks to fill from qty x price

# ---------- 3. Returns ----------
src = orders.sample(N_RETURNS, replace=True, random_state=1).reset_index(drop=True)
ret_dates = [pd.Timestamp(d) + pd.Timedelta(days=int(x)) for d, x in
             zip(pd.to_datetime(src["order_date"], format="mixed", dayfirst=False), rng.integers(1, 40, N_RETURNS))]
ret_dates = [min(d, END) for d in ret_dates]
returns = pd.DataFrame({
    "return_id": [f"RET{i:09d}" for i in range(1, N_RETURNS + 1)],
    "order_id": make_messy_ids(src["order_id"].tolist()),
    "style_code": src["style_code"],
    "return_date": messy_dates(ret_dates, rng.integers(0, 4, N_RETURNS)),
    "return_reason": pick(["Poor Quality", "Too Small", "Not as Described", "Damaged", "Changed Mind",
                           "Too Large", "Wrong Item", "Faulty", "Late Delivery", "Other"], N_RETURNS),
    "return_quantity": np.minimum(rng.integers(1, 4, N_RETURNS), src["quantity"]).astype(float),
    "return_status": pick(["Approved", "Received", "Closed", "Pending", "Rejected"], N_RETURNS,
                          [0.30, 0.24, 0.22, 0.12, 0.12]),
    "return_channel": pick(["Online", "Store", "Courier", "Marketplace"], N_RETURNS),
    "reported_unit_value": src["unit_price"],
})
# a few returns point at orders that do not exist (orphans)
orphan = rng.choice(N_RETURNS, 40, replace=False)
returns.loc[orphan, "order_id"] = [f"ORD{x:08d}" for x in rng.integers(90_000_000, 99_999_999, 40)]

# ---------- 4. Refunds (order level, no style) ----------
ref_src = returns.sample(N_REFUNDS, random_state=2).reset_index(drop=True)
ref_amount = (ref_src["return_quantity"] * ref_src["reported_unit_value"]).to_numpy()
ref_amount = ref_amount * pick([1.0, 1.0, 1.0, 0.8, 1.2], N_REFUNDS)         # some over / under refunds
ref_dates = [min(pd.to_datetime(d, format="mixed") + pd.Timedelta(days=int(x)), END)
             for d, x in zip(ref_src["return_date"], rng.integers(1, 15, N_REFUNDS))]
refunds = pd.DataFrame({
    "refund_id": [f"RF{i:09d}" for i in range(1, N_REFUNDS + 1)],
    "order_id": ref_src["order_id"].str.strip().str.upper(),
    "refund_date": messy_dates(ref_dates, rng.integers(0, 4, N_REFUNDS)),
    "refund_amount": ref_amount.round(2),
    "refund_status": pick(["Paid", "Pending", "Failed", "Reversed"], N_REFUNDS, [0.76, 0.10, 0.09, 0.05]),
    "refund_method": pick(["Original Payment", "Gift Card", "Store Credit", "Bank Transfer"], N_REFUNDS),
    "currency": pick(["GBP", "EUR"], N_REFUNDS, [0.8, 0.2]),
})

# ---------- 5. Calendar ----------
days = pd.date_range("2023-01-01", "2026-12-31", freq="D")
calendar = pd.DataFrame({
    "calendar_date": days.strftime("%Y-%m-%d"),
    "year": days.year,
    "month_number": days.month,
    "month_name": days.strftime("%B"),
    "quarter": "Q" + days.quarter.astype(str),
    "week_number": days.isocalendar().week.to_numpy(),
    "year_month": days.strftime("%Y-%m"),
    "period_key": days.strftime("%YP%m"),
    "financial_year": [f"{y}/{y + 1}" if m >= 4 else f"{y - 1}/{y}" for y, m in zip(days.year, days.month)],
    "is_weekend": np.where(days.dayofweek >= 5, "Y", "N"),
})

# ---------- Add duplicates on purpose ----------
returns = pd.concat([returns, returns.sample(30, random_state=3)], ignore_index=True)    # exact copies
orders = pd.concat([orders, orders.sample(20, random_state=4)], ignore_index=True)
refunds = pd.concat([refunds, refunds.sample(20, random_state=5)], ignore_index=True)

for name, df in [("01_returns", returns), ("02_orders", orders), ("03_product_master", products),
                 ("04_refunds", refunds), ("05_calendar", calendar)]:
    df.to_csv(OUT / f"{name}.csv", index=False)
    print(f"{name}.csv  {len(df):,} rows")
print("Fake sample data written to the 'data' folder.")
