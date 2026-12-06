# ============================================================================
# CHUNK 04 of 12 - HELPER TOOLS PART 3 - DUPLICATES AND PROFILING
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 05.
# WHAT IT DOES: Tools for exact and business-key duplicates, possible duplicates, and the column health check.
# YOU WILL SEE: 'Helper tools ready'.
# ============================================================================

# ---------- 2d. Duplicate tool ----------
def helper_columns(df):
    """Columns we add for traceability; they are ignored when comparing rows."""
    return [c for c in df.columns if c == "source_row" or c.endswith(("_raw", "_format", "_quality", "_malformed"))]


def remove_duplicates(df, table, key_cols, id_col, money_cols=()):
    """
    1. EXACT duplicate: every business column is the same AFTER cleaning (so 'ord1' and 'ORD1' copies are
       caught too). Keep the first copy, log the others.
    2. BUSINESS-KEY duplicate: same key (e.g. same return_id) but some values differ.
       Keep the most complete row; if it has blanks that another copy has filled, take them from that copy.
       Where two copies disagree, the kept row's value wins and the disagreement is logged.
    Rows with a blank key are not touched here (they are reported as missing keys).
    """
    compare = [c for c in df.columns if c not in helper_columns(df)]
    before = len(df)

    # ---- 1. exact duplicates ----
    first_row = df.groupby(compare, dropna=False, sort=False)["source_row"].transform("first")
    exact = df["source_row"] != first_row
    removed_exact = df[exact]
    add_exceptions(removed_exact, table, "EXACT_DUPLICATE", "Removed", "Removed, first copy kept",
                   "Row is identical to an earlier row after cleaning", id_col,
                   "same as source_row " + first_row[exact].astype(int).astype(str))
    log_decision(table, "duplicates", "exact duplicates (after cleaning)", exact.sum(), "removed, first copy kept")
    df = df[~exact]

    # ---- 2. business-key duplicates ----
    has_key = df[key_cols].notna().all(axis=1)
    keyed, no_key = df[has_key], df[~has_key]
    in_group = keyed.duplicated(key_cols, keep=False)
    single, multi = keyed[~in_group], keyed[in_group]
    removed_key = multi.iloc[0:0]
    if len(multi):
        multi = multi.assign(_filled=multi[compare].notna().sum(axis=1)).sort_values(
            ["_filled", "source_row"], ascending=[False, True])
        kept_first = multi.groupby(key_cols, sort=False).head(1)
        removed_key = multi[~multi["source_row"].isin(kept_first["source_row"])].drop(columns="_filled")

        # which columns disagree inside each key group
        value_cols = [c for c in compare if c not in key_cols]
        differs = multi.groupby(key_cols, sort=False)[value_cols].nunique() > 1
        differ_text = differs.apply(lambda r: ", ".join(r.index[r]) or "blanks only", axis=1).rename("differs")
        removed_key = removed_key.merge(differ_text.reset_index(), on=key_cols, how="left")
        kept_row = kept_first.set_index(key_cols)["source_row"]
        kept_ref = removed_key.set_index(key_cols).index.map(kept_row)
        add_exceptions(removed_key, table, "BUSINESS_KEY_DUPLICATE", "Removed",
                       "Removed, most complete copy kept (blanks filled from other copies)",
                       f"Same {' + '.join(key_cols)} appears more than once with different values", id_col,
                       "kept source_row " + pd.Series(kept_ref, index=removed_key.index).astype(int).astype(str)
                       + "; differs in: " + removed_key["differs"])
        removed_key = removed_key.drop(columns="differs")

        merged = multi.drop(columns="_filled").groupby(key_cols, sort=False, as_index=False).first()  # fill blanks
        merged = merged[df.columns]
        for c in money_cols:
            add_ledger(table, c, "filled from duplicate copy", len(merged),
                       merged[c].sum() - kept_first[c].sum())
        df = pd.concat([single, merged, no_key])
    log_decision(table, "duplicates", f"business-key duplicates on {key_cols}", len(removed_key),
                 "removed, most complete copy kept, blanks filled from the other copies")

    df = df.sort_values("source_row").reset_index(drop=True)
    assert len(df) + len(removed_exact) + len(removed_key) == before, "Rows lost in duplicate step!"
    return df, removed_exact, removed_key


def flag_possible_duplicates(df, table, cols, id_col):
    """Different IDs but the same content: kept (could be genuine), flagged for review."""
    full = df[cols].notna().all(axis=1)
    mask = full & df.duplicated(cols, keep=False)
    df["flag_possible_duplicate"] = mask
    add_exceptions(df[mask], table, "POSSIBLE_DUPLICATE", "Warning", "Kept, flagged for review",
                   f"Different {id_col} but same {', '.join(cols)}", id_col)
    log_decision(table, "duplicates", f"possible duplicates (different {id_col}, same details)", mask.sum(),
                 "kept, flagged for review")
    return df

# ---------- 2e. Profiling ----------
def profile(df, table, stage):
    """Health check of every column: blanks, distinct values and examples."""
    cols = [c for c in df.columns if c not in helper_columns(df)]
    rows = [{"stage": stage, "table": table, "column": c, "rows": len(df),
             "blank": int(df[c].isna().sum()), "blank_pct": round(df[c].isna().mean() * 100, 2),
             "distinct": int(df[c].nunique()),
             "examples": ", ".join(df[c].dropna().astype(str).unique()[:4])} for c in cols]
    return pd.DataFrame(rows)


print("Helper tools ready")

print("STEP 2 (PART 3 OF 3) COMPLETED - duplicate and profiling tools ready")
