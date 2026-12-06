# ============================================================================
# CHUNK 13 of 13 - STEP 17: MACHINE LEARNING FORECAST
# ============================================================================
# HOW TO USE : run chunks 01-12 first, then paste this into a NEW cell and run it.
#              Needs scikit-learn once:  pip install scikit-learn
# WHAT IT DOES: forecasts the next 6 months of (1) GBP refunds paid and
#              (2) units returned, using a Random Forest model.
# HOW, IN 5 STEPS
#   17a. Monthly totals from the CLEANED data (chunks 01-12)
#   17b. Keep only COMPLETE months (first months ramp up, last months tail off)
#   17c. Build features: same month last year, last 1-3 months, 3-month average
#   17d. TEST the model on the last 6 known months, against 2 simple methods
#   17e. Forecast the next 6 months with whichever method was most accurate
# WHY TEST AGAINST SIMPLE METHODS
#   A model is only useful if it beats "next month = last month" and
#   "next month = average of the last 3 months". If it doesn't, we say so.
# Lines starting with "# >>" are explanations.
# ============================================================================

# >> Random Forest = many decision trees that each make a guess; the model takes their average.
# >> mean_absolute_error = average size of the mistake, in £ or units.
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error

# >> Settings for this step
FORECAST_MONTHS = 6     # how many months ahead to forecast
TEST_MONTHS = 6         # how many known months to hold back for testing
WARM_UP_MONTHS = 3      # first months after orders start are incomplete (returns come later)

# ---- 17a. Monthly totals from the cleaned data ----

# >> Paid GBP refunds only (same rule as the KPIs), with a valid date
paid = refunds[refunds["refund_status_group"].eq("Paid") & refunds["currency"].eq(BASE_CURRENCY)
               & refunds["refund_date"].notna()].copy()
paid["month"] = paid["refund_date"].dt.to_period("M")          # 2025-03-14 -> 2025-03

rets = return_lines[return_lines["return_date"].notna()].copy()
rets["month"] = rets["return_date"].dt.to_period("M")

# >> One row per month, two columns: the two things we forecast
monthly_ml = pd.DataFrame({
    "refunds_paid_gbp": paid.groupby("month")["refund_amount"].sum(),
    "units_returned": rets.groupby("month")["return_quantity"].sum(),
})

# ---- 17b. Keep only complete months ----

# >> Returns and refunds happen AFTER orders. So:
# >>   - the first months after orders start are too low (earlier orders are not in the data)
# >>   - months after orders stop are too low (no new orders to return)
# >> We keep months from (first order month + 3) to (last order month).
order_months = orders["order_date"].dropna().dt.to_period("M")
first_month = order_months.min() + WARM_UP_MONTHS
last_month = order_months.max()
complete = pd.period_range(first_month, last_month, freq="M")

left_out = monthly_ml[~monthly_ml.index.isin(complete)].copy()
left_out["reason"] = np.where(left_out.index < first_month,
                              "Before warm-up: returns of earlier orders are missing",
                              "After last order month: no new orders to return")
monthly_ml = monthly_ml.reindex(complete, fill_value=0)       # a month with no data = 0
print(f"Training months: {first_month} to {last_month} ({len(monthly_ml)} months); "
      f"left out: {len(left_out)} incomplete months")


# ---- 17c. Features ----

# >> TOOL: turn one monthly series into a table the model can learn from.
# >> Each row = one month. The model learns: "given these clues, what was the actual?"
# >>   lag_1, lag_2, lag_3 = value 1, 2, 3 months earlier
# >>   lag_12              = same month last year (catches seasonality, e.g. after Christmas)
# >>   rolling_3           = average of the 3 previous months
# >>   month_of_year       = 1-12
# >> .shift(1) moves values down one row, so each month only sees the PAST (no cheating).
def make_features(series):
    df = pd.DataFrame({"actual": series.astype(float)})
    df["month_of_year"] = df.index.month
    df["lag_1"] = df["actual"].shift(1)
    df["lag_2"] = df["actual"].shift(2)
    df["lag_3"] = df["actual"].shift(3)
    df["lag_12"] = df["actual"].shift(12)
    df["rolling_3"] = df["actual"].shift(1).rolling(3).mean()
    return df

FEATURES = ["month_of_year", "lag_1", "lag_2", "lag_3", "lag_12", "rolling_3"]


# >> TOOL: forecast the next N months one at a time. Each forecast is added to the
# >> history, so the next month's lags can use it ("recursive" forecast).
def forecast_ahead(history, n_months, method, model=None):
    series = history.astype(float).copy()
    out = []
    for _ in range(n_months):
        next_month = series.index[-1] + 1
        if method == "Random Forest":
            extended = pd.concat([series, pd.Series([np.nan], index=[next_month])])
            row = make_features(extended).iloc[[-1]][FEATURES]
            value = float(model.predict(row)[0])
        elif method == "Last month":
            value = float(series.iloc[-1])
        else:  # "3-month average"
            value = float(series.iloc[-3:].mean())
        series = pd.concat([series, pd.Series([value], index=[next_month])])
        out.append((next_month, value))
    return out


# ---- 17d + 17e. Test, choose, forecast - for each target ----

backtest_rows, accuracy_rows, forecast_rows, importance_rows = [], [], [], []

for target in ["refunds_paid_gbp", "units_returned"]:
    table = make_features(monthly_ml[target]).dropna()        # drop first 12 months (no lag_12 yet)
    train, test = table.iloc[:-TEST_MONTHS], table.iloc[-TEST_MONTHS:]

    # >> TEST: train only on the older months, predict the last 6 known months
    model = RandomForestRegressor(n_estimators=300, max_depth=4, random_state=42)  # random_state = same result every run
    model.fit(train[FEATURES], train["actual"])
    predictions = {
        "Random Forest": model.predict(test[FEATURES]),
        "Last month": test["lag_1"].values,
        "3-month average": test["rolling_3"].values,
    }
    for month, actual, rf, last, avg in zip(test.index, test["actual"], predictions["Random Forest"],
                                            predictions["Last month"], predictions["3-month average"]):
        backtest_rows.append({"target": target, "month": str(month), "actual": round(actual, 2),
                              "random_forest": round(rf, 2), "last_month": round(last, 2),
                              "three_month_average": round(avg, 2)})

    # >> ACCURACY: MAE = average mistake; MAPE = average mistake as % of the actual
    scores = {}
    for method, pred in predictions.items():
        mae = mean_absolute_error(test["actual"], pred)
        mape = float(np.mean(np.abs((test["actual"] - pred) / test["actual"])) * 100)
        scores[method] = mae
        accuracy_rows.append({"target": target, "method": method, "MAE": round(mae, 2), "MAPE_pct": round(mape, 1)})
    best = min(scores, key=scores.get)                        # lowest average mistake wins
    for r in accuracy_rows:
        if r["target"] == target:
            r["chosen"] = "YES" if r["method"] == best else ""

    # >> FORECAST: retrain on ALL complete months, then forecast with the winning method
    final_model = RandomForestRegressor(n_estimators=300, max_depth=4, random_state=42)
    final_model.fit(table[FEATURES], table["actual"])
    for month, value in forecast_ahead(monthly_ml[target], FORECAST_MONTHS, best, final_model):
        forecast_rows.append({"target": target, "month": str(month), "forecast": round(value, 2), "method": best})

    # >> Which clues the Random Forest relied on most (adds up to 100%)
    for feat, imp in zip(FEATURES, final_model.feature_importances_):
        importance_rows.append({"target": target, "feature": feat, "importance_pct": round(imp * 100, 1)})

    print(f"{target}: best method in test = {best} "
          f"(average mistake {scores[best]:,.0f}; Random Forest {scores['Random Forest']:,.0f})")

backtest = pd.DataFrame(backtest_rows)
accuracy = pd.DataFrame(accuracy_rows)
forecast = pd.DataFrame(forecast_rows)
importance = pd.DataFrame(importance_rows)
history_out = monthly_ml.round(2).rename_axis("month").reset_index().assign(month=lambda d: d["month"].astype(str))
left_out_out = left_out.round(2).rename_axis("month").reset_index().assign(month=lambda d: d["month"].astype(str))

# ---- Save ----
write_excel(OUTPUT_PATH / "06_forecast.xlsx", {
    "Forecast": forecast,
    "Accuracy Test": accuracy,
    "Test Months Detail": backtest,
    "Monthly History": history_out,
    "Months Left Out": left_out_out,
    "Feature Importance": importance,
    "Read Me": pd.DataFrame({"note": [
        "Forecast of GBP refunds paid and units returned, next 6 months.",
        f"Trained on complete months only: {first_month} to {last_month}.",
        "Tested on the last 6 known months against two simple methods; the most accurate method is used.",
        "MAE = average mistake. MAPE = average mistake as % of the actual.",
        "EUR refunds are not included (no exchange rate given).",
    ]}),
})

# >> A chart: history + forecast, one picture per target (skipped if matplotlib is missing)
try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(2, 1, figsize=(10, 7))
    for ax, target in zip(axes, ["refunds_paid_gbp", "units_returned"]):
        hist = monthly_ml[target]
        fc = forecast[forecast["target"] == target]
        ax.plot(hist.index.to_timestamp(), hist.values, label="Actual")
        ax.plot(pd.PeriodIndex(fc["month"], freq="M").to_timestamp(), fc["forecast"], "--", label="Forecast")
        ax.set_title({"refunds_paid_gbp": "Refunds Paid (GBP)", "units_returned": "Units Returned"}[target])
        ax.legend()
    fig.tight_layout()
    fig.savefig(OUTPUT_PATH / "06_forecast_chart.png", dpi=120)
    plt.close(fig)
except ImportError:
    print("matplotlib not installed - chart skipped")

print(accuracy.to_string(index=False))
print()
print(forecast.to_string(index=False))

print("STEP 17 COMPLETED - Machine learning forecast")
