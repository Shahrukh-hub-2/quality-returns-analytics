# ============================================================================
# CHUNK 01 of 12 - SETTINGS
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 02.
# WHAT IT DOES: Sets the folder, output folder and business rules (status, reason, currency). The only place you may ever change anything.
# YOU WILL SEE: Input folder and output folder paths.
# ============================================================================

# ## STEP 1: Settings
# The only place you may ever need to change something. Business rules are kept here as simple
# lists, so a new status or reason value can be added without touching the logic.

import os
import re
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 50)

# Project folder with the 5 CSV files (can also be set with the RETURNS_DATA_FOLDER environment variable)
BASE_PATH = Path(os.environ.get("RETURNS_DATA_FOLDER", "data"))   # put the 5 CSV files in a "data" folder

# Each run gets its own output folder, so earlier results are never overwritten
RUN_ID = datetime.now().strftime("%Y%m%d_%H%M%S")
OUTPUT_PATH = BASE_PATH / "output" / f"run_{RUN_ID}"
CLEAN_PATH = OUTPUT_PATH / "clean"

# A word that appears in each file name. The newest matching file is used.
FILE_KEYWORDS = {
    "returns": "return",
    "orders": "order",
    "products": "product",
    "refunds": "refund",
    "calendar": "calendar",
}

# Columns each file must have (names are tidied first, so "Return ID" also works)
REQUIRED_COLUMNS = {
    "returns": ["return_id", "order_id", "style_code", "return_date", "return_reason", "return_quantity",
                "return_status", "return_channel", "reported_unit_value"],
    "orders": ["order_id", "customer_id", "order_date", "style_code", "quantity", "unit_price",
               "sales_value", "sales_channel", "order_status"],
    "products": ["style_code", "style_description", "category", "product_area", "supplier_id",
                 "launch_date", "standard_unit_cost", "active_flag"],
    "refunds": ["refund_id", "order_id", "refund_date", "refund_amount", "refund_status",
                "refund_method", "currency"],
    "calendar": ["calendar_date", "year", "month_number", "month_name", "quarter", "week_number",
                 "year_month", "period_key", "financial_year", "is_weekend"],
}

# Grain = what ONE row means in each file. This is the business key used for duplicate checks.
GRAIN = {
    "returns": ["return_id"],                  # one row per return
    "orders": ["order_id", "style_code"],      # one row per order line (assumption: one line per style per order)
    "products": ["style_code"],                # one row per style
    "refunds": ["refund_id"],                  # one row per refund (refunds are at ORDER level, no style)
    "calendar": ["calendar_date"],             # one row per day
}

BASE_CURRENCY = "GBP"        # refunds in other currencies are kept but not compared (no exchange rates given)
MONEY_TOLERANCE = 0.01       # differences up to 1p are treated as rounding
MIN_UNITS_FOR_STYLE_RANK = 10  # a style needs this many units sold before it is ranked on return rate

# Refund status -> what it means for money
REFUND_STATUS_GROUP = {
    "Paid": "Paid", "Completed": "Paid", "Processed": "Paid", "Refunded": "Paid", "Success": "Paid",
    "Pending": "Pending", "Processing": "Pending", "Initiated": "Pending", "In Progress": "Pending",
    "Failed": "Failed", "Cancelled": "Failed", "Declined": "Failed", "Rejected": "Failed", "Reversed": "Failed",
    "Unknown": "Unknown",
}
# Return status -> is the return valid for a refund?
RETURN_STATUS_GROUP = {
    "Approved": "Accepted", "Received": "Accepted", "Completed": "Accepted", "Refunded": "Accepted",
    "Processed": "Accepted", "Accepted": "Accepted", "Closed": "Accepted",   # assumption: Closed = return completed
    "Pending": "In Progress", "In Transit": "In Progress", "Requested": "In Progress", "Initiated": "In Progress",
    "Rejected": "Rejected", "Cancelled": "Rejected", "Declined": "Rejected",
}
# Return reason -> business group
REASON_GROUP = {
    "Faulty": "Product Quality", "Poor Quality": "Product Quality", "Damaged": "Product Quality",
    "Defective": "Product Quality", "Not As Described": "Product Quality",
    "Wrong Size": "Fit / Size", "Too Small": "Fit / Size", "Too Large": "Fit / Size", "Poor Fit": "Fit / Size",
    "Wrong Item": "Fulfilment Error", "Late Delivery": "Fulfilment Error", "Missing Parts": "Fulfilment Error",
    "Changed Mind": "Customer Choice", "No Longer Needed": "Customer Choice", "Better Price": "Customer Choice",
    "Not Recorded": "Not Recorded", "Other": "Other",
}

print("Input folder :", BASE_PATH)
print("Output folder:", OUTPUT_PATH)

print("STEP 1 COMPLETED - Settings")
