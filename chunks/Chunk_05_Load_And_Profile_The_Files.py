# ============================================================================
# CHUNK 05 of 12 - LOAD AND PROFILE THE FILES
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 06.
# WHAT IT DOES: Finds the 5 files, reads everything as text, checks the columns, keeps an untouched copy, and profiles the raw data.
# YOU WILL SEE: Rows per file, and a table of duplicates and blanks as received.
# ============================================================================

# ## STEP 3: Find and load the files
# - Finds each file by a keyword in its name, so new files with new dates in the name still work.
# - Reads **every column as text first**, so pandas cannot quietly turn bad values into blanks.
# - Tidies column names and stops with a clear message if a required column is missing.
# - Adds `source_row` (the row number as seen in Excel) so any record can be traced back.
# - Keeps an untouched copy (`raw`) for the reconciliation at the end.

def find_file(keyword):
    matches = [f for f in BASE_PATH.glob("*.csv") if keyword in f.name.lower()]
    if keyword == "order":   # 'order' must not pick up other files by mistake
        matches = [f for f in matches if "return" not in f.name.lower() and "refund" not in f.name.lower()]
    if not matches:
        raise FileNotFoundError(f"No CSV with '{keyword}' in its name in {BASE_PATH}")
    return max(matches, key=lambda f: f.stat().st_mtime)   # newest file wins


raw, source_files = {}, {}
for table, keyword in FILE_KEYWORDS.items():
    path = find_file(keyword)
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding_errors="replace")
    df.columns = [tidy_header(c) for c in df.columns]
    missing = [c for c in REQUIRED_COLUMNS[table] if c not in df.columns]
    if missing:
        raise KeyError(f"{path.name} is missing columns {missing}. Found: {list(df.columns)}")
    for c in REQUIRED_COLUMNS[table]:
        df[c] = blank_to_missing(df[c])
    df = df[REQUIRED_COLUMNS[table]].copy()
    df.insert(0, "source_row", np.arange(2, len(df) + 2))
    raw[table], source_files[table] = df, path.name
    print(f"{table:9s} <- {path.name:30s} rows: {len(df):>9,}")

# working copies; raw stays untouched
returns, orders, products, refunds, calendar = (raw[t].copy() for t in FILE_KEYWORDS)

print("STEP 3 COMPLETED - Find and load the files")

# ## STEP 4: Profile the raw data (before any change)
# Shows blanks, distinct values and exact duplicates as they arrive. This is the "before" picture
# in the data quality assessment.

profile_before = pd.concat([profile(df, t, "before") for t, df in raw.items()], ignore_index=True)
raw_overview = pd.DataFrame([{
    "table": t, "source_file": source_files[t], "rows": len(df), "columns": len(df.columns) - 1,
    "exact_duplicates_as_received": int(df.drop(columns="source_row").duplicated().sum()),
    "cells_blank": int(df.drop(columns="source_row").isna().sum().sum()),
} for t, df in raw.items()])
print(raw_overview.to_string(index=False))

print("STEP 4 COMPLETED - Profile the raw data (before any change)")
