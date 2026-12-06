# ============================================================================
# CHUNK 02 of 12 - HELPER TOOLS PART 1 - AUDIT TRAIL AND CLEANING
# ============================================================================
# HOW TO USE : paste into a NEW notebook cell, run it (Shift+Enter), then go to chunk 03.
# WHAT IT DOES: Creates the decision log, exception list and tools to clean IDs, text and numbers. Nothing runs on data yet.
# YOU WILL SEE: Nothing (it only defines tools). Run it once.
# ============================================================================

# ## STEP 2: Helper tools
# Small reusable functions used by all the steps below.
# - **Audit trail:** every rule is written to a decision log, every problem row to the exception list.
# - **Cleaning tools:** IDs, text, numbers and dates.
# - **Duplicate tool:** exact and business-key duplicates.

# ---------- 2a. Audit trail ----------
decision_log = []      # one line per rule: what we did and to how many rows
exception_frames = []  # problem rows, combined into the exception report at the end
ledger = []            # values we filled in or worked out, so reconciliation can explain differences

EXCEPTION_INFO = {}    # exception type -> plain-English explanation (shown in the summary sheet)


def log_decision(table, step, issue, rows, action):
    """Write one line to the decision log."""
    decision_log.append({"table": table, "step": step, "issue": issue,
                         "rows_affected": int(rows), "action_taken": action})


def add_exceptions(rows, table, exc_type, severity, action, explanation, id_col, detail=""):
    """
    Copy problem rows into the exception list. The rows are NOT removed from the data here.
    severity: Error = record cannot be fully used, Warning = used with caution,
              Removed = duplicate taken out, Info = value recovered from another source.
    """
    EXCEPTION_INFO[exc_type] = explanation
    if rows is None or len(rows) == 0:
        return
    exception_frames.append(pd.DataFrame({
        "exception_type": exc_type,
        "severity": severity,
        "source_table": table,
        "record_id": rows[id_col].values if id_col in rows else pd.NA,
        "order_id": rows["order_id"].values if "order_id" in rows else pd.NA,
        "source_row": rows["source_row"].values,
        "detail": detail.values if isinstance(detail, pd.Series) else detail,
        "action_taken": action,
    }))


def add_ledger(table, column, step, rows, amount):
    """Record a value that was filled in or worked out (used in reconciliation)."""
    ledger.append({"table": table, "column": column, "step": step,
                   "rows": int(rows), "amount": round(float(amount), 2)})

# ---------- 2b. Cleaning tools ----------
BLANK_WORDS = {"", "na", "n/a", "nan", "null", "none", "-", "--", "?", "#n/a", "nat"}


def tidy_header(name):
    """'Return ID' / 'ReturnID' / 'return-id' -> 'return_id'"""
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", str(name).strip())
    name = re.sub(r"[^A-Za-z0-9]+", "_", name)
    return name.strip("_").lower()


def blank_to_missing(s):
    """Trim spaces and turn blank-looking text (NA, null, -) into a real missing value."""
    s = s.str.strip()
    return s.mask(s.str.lower().isin(BLANK_WORDS))


def clean_text(s, case="title"):
    """Trim, remove double spaces and fix casing: 'WOMENSWEAR', 'womenswear' -> 'Womenswear'."""
    s = s.str.replace(r"\s+", " ", regex=True).str.strip()
    return s.str.upper() if case == "upper" else s.str.title()


def parse_number(s):
    """'£1,234.50' -> 1234.5, '(5)' -> -5. Returns numbers and a mask of text that could not be read."""
    txt = (s.str.replace(r"[£$€,\s]", "", regex=True)
            .str.replace(r"^\((.*)\)$", r"-\1", regex=True))
    num = pd.to_numeric(txt, errors="coerce")
    unreadable = s.notna() & num.isna()
    return num.astype("float64"), unreadable


def learn_id_format(s):
    """Find the usual letter prefix and number length of an ID column, e.g. 'ORD' + 8 digits."""
    parts = s.dropna().str.upper().str.replace(r"[^A-Z0-9]", "", regex=True).str.extract(r"^([A-Z]*)(\d+)$")
    prefix = parts[0][parts[0] != ""].mode()
    width = parts[1].str.lstrip("0").str.len().max()   # longest number without leading zeros
    usual_width = parts[1].str.len().mode()
    prefix = prefix.iloc[0] if len(prefix) else ""
    width = int(max(width if pd.notna(width) else 0, usual_width.iloc[0] if len(usual_width) else 0))
    return prefix, width


def standardise_id(s, prefix, width):
    """
    Make IDs match across files: ' ord-00068539 ', 'ORD68539', '68539', 'ord_00068539' -> 'ORD00068539'.
    Returns the clean ID and a True/False mask of IDs that still do not fit the expected pattern.
    """
    raw = s.copy()
    clean = s.str.upper().str.replace(r"[^A-Z0-9]", "", regex=True)
    parts = clean.str.extract(r"^([A-Z]*)(\d+)$")
    letters = parts[0].mask(parts[0] == "", prefix)                 # add the prefix if it was missing
    digits = parts[1].str.lstrip("0").str.zfill(width)              # same number length everywhere
    rebuilt = letters + digits
    result = rebuilt.where(parts[1].notna(), clean)                  # keep text we could not rebuild
    result = result.mask(result == "")
    malformed = result.notna() & ~result.str.fullmatch(rf"{re.escape(prefix)}\d{{{width}}}").fillna(False)
    return result, malformed & raw.notna()

print("STEP 2 (PART 1 OF 3) COMPLETED - audit trail and cleaning tools ready")
