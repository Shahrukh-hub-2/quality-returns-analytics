# ============================================================================
# CHUNK 03 of 12 - HELPER TOOLS PART 2 - DATE TOOLS
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 04.
# WHAT IT DOES: Tools that read mixed date formats (29/01/2026, 03-22-2026, 24-Nov-2025) and label each date Valid / Ambiguous / Invalid / Missing.
# YOU WILL SEE: Nothing (it only defines tools).
# ============================================================================

# ---------- 2c. Date tools ----------
MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
NUMERIC_DATE = r"^(\d{1,2})([-/.])(\d{1,2})[-/.](\d{4}|\d{2})$"   # 29/01/2026, 03-22-2026, 05.04.26


def strip_time(s):
    """Remove a time part like ' 00:00:00' from a date text."""
    return s.str.strip().str.replace(r"[T ]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?$", "", regex=True)


def learn_date_rule(series_list):
    """
    For numbers-only dates like 03/04/2026 we must know if the file writes day or month first.
    We learn it from the data, per separator: if the first number is ever above 12 it must be a day,
    if the second number is ever above 12 the month comes first. Default is UK (day first).
    """
    txt = pd.concat([strip_time(s.dropna()) for s in series_list], ignore_index=True)
    parts = txt.str.extract(NUMERIC_DATE).dropna()
    rows = []
    for sep, grp in parts.groupby(1):
        first, second = grp[0].astype(int), grp[2].astype(int)
        day_first_evidence = int(((first > 12) & (second <= 12)).sum())
        month_first_evidence = int(((second > 12) & (first <= 12)).sum())
        rule = "MDY" if month_first_evidence > day_first_evidence else "DMY"
        rows.append({"separator": sep, "values_seen": len(grp), "evidence_day_first": day_first_evidence,
                     "evidence_month_first": month_first_evidence, "rule_used": rule,
                     "reading": "MM{0}DD{0}YYYY".format(sep) if rule == "MDY" else "DD{0}MM{0}YYYY".format(sep)})
    return pd.DataFrame(rows, columns=["separator", "values_seen", "evidence_day_first",
                                       "evidence_month_first", "rule_used", "reading"])


def parse_dates(s, rules):
    """
    Convert a date column with mixed formats WITHOUT guessing. Supported:
      2026-01-29, 2026/01/29, 20260129, 29/01/2026, 01-29-2026, 29.01.26, 29-Jan-2026, 29 January 2026, Jan 29 2026
    Returns: dates, format used, and a quality label per row:
      Valid | Ambiguous (day and month both 12 or less, read with the learned rule) | Missing | Invalid
    """
    rule_by_sep = dict(zip(rules["separator"], rules["rule_used"])) if len(rules) else {}
    txt = strip_time(s)
    y = pd.Series(np.nan, index=s.index); m = y.copy(); d = y.copy()
    fmt = pd.Series(pd.NA, index=s.index, dtype="object")
    ambiguous = pd.Series(False, index=s.index)

    iso = txt.str.extract(r"^(\d{4})([-/.])(\d{1,2})[-/.](\d{1,2})$")          # 2026-01-29
    ok = iso[0].notna()
    y[ok], m[ok], d[ok] = iso[0][ok].astype(float), iso[2][ok].astype(float), iso[3][ok].astype(float)
    fmt[ok] = "YYYY" + iso[1][ok] + "MM" + iso[1][ok] + "DD"

    comp = txt.str.extract(r"^(\d{4})(\d{2})(\d{2})$")                          # 20260129
    ok = comp[0].notna() & fmt.isna()
    y[ok], m[ok], d[ok] = comp[0][ok].astype(float), comp[1][ok].astype(float), comp[2][ok].astype(float)
    fmt[ok] = "YYYYMMDD"

    num = txt.str.extract(NUMERIC_DATE)                                         # 29/01/2026 or 01-29-2026
    ok = num[0].notna() & fmt.isna()
    a, b = num[0][ok].astype(float), num[2][ok].astype(float)
    year = num[3][ok].astype(float); year = year.where(year >= 100, year + 2000)
    sep = num[1][ok]
    month_first = sep.map(lambda x: rule_by_sep.get(x, "DMY") == "MDY").astype(bool)
    month_first = (month_first | ((b > 12) & (a <= 12))) & ~((a > 12) & (b <= 12))  # a number > 12 decides
    y[ok] = year
    m[ok] = np.where(month_first, a, b)
    d[ok] = np.where(month_first, b, a)
    fmt[ok] = np.where(month_first, "MM" + sep + "DD" + sep + "YYYY", "DD" + sep + "MM" + sep + "YYYY")
    ambiguous[ok] = (a <= 12) & (b <= 12) & (a != b)

    dmon = txt.str.extract(r"^(\d{1,2})[-/ ]([A-Za-z]{3,9})[-/ ,]+(\d{4})$")     # 29-Jan-2026
    ok = dmon[0].notna() & fmt.isna()
    y[ok], d[ok] = dmon[2][ok].astype(float), dmon[0][ok].astype(float)
    m[ok] = dmon[1][ok].str[:3].str.lower().map(MONTHS)
    fmt[ok] = "DD-Mon-YYYY"

    mond = txt.str.extract(r"^([A-Za-z]{3,9})[-/ ](\d{1,2}),?[-/ ](\d{4})$")    # Jan 29 2026
    ok = mond[0].notna() & fmt.isna()
    y[ok], d[ok] = mond[2][ok].astype(float), mond[1][ok].astype(float)
    m[ok] = mond[0][ok].str[:3].str.lower().map(MONTHS)
    fmt[ok] = "Mon DD YYYY"

    dates = pd.to_datetime(pd.DataFrame({"year": y, "month": m, "day": d}), errors="coerce")  # 31/02 -> invalid
    dates = dates.astype("datetime64[ns]")
    quality = np.select([txt.isna(), dates.isna(), ambiguous.fillna(False).astype(bool)], ["Missing", "Invalid", "Ambiguous"], "Valid")
    return dates, fmt, pd.Series(quality, index=s.index)


def apply_dates(df, table, col, rules, valid_range=None):
    """Replace a text date column with real dates and add <col>_raw, <col>_format and <col>_quality."""
    df[f"{col}_raw"] = df[col]
    df[col], df[f"{col}_format"], df[f"{col}_quality"] = parse_dates(df[col], rules)
    if valid_range is not None:  # a date outside the calendar file cannot get month/period attributes
        lo, hi = valid_range
        out = df[col].notna() & ((df[col] < lo) | (df[col] > hi))
        df.loc[out, f"{col}_quality"] = "Out Of Range"
    counts = df[f"{col}_quality"].value_counts()
    for q in ["Ambiguous", "Missing", "Invalid", "Out Of Range"]:
        if counts.get(q, 0):
            log_decision(table, "dates", f"{col}: {q.lower()}", counts[q],
                         {"Ambiguous": "read with the learned day/month rule, flagged",
                          "Missing": "kept row, flagged", "Invalid": "kept row, date left blank, flagged",
                          "Out Of Range": "kept date, flagged (no calendar attributes)"}[q])
    return df

print("STEP 2 (PART 2 OF 3) COMPLETED - date tools ready")
