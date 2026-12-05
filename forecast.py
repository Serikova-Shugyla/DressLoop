"""
AI proof of concept: weekly demand forecast for the dress rental.

Data:    all rental requests per week = bookings + lost requests (by request date),
         December 2025 - November 2026, from dressloop.db
Method:  supervised machine learning - linear regression (scikit-learn).
         Features: requests last week, average of last 4 weeks, prom season flag,
         toi season flag (June - September), December flag (corporate parties).
Baselines: naive (next week = last week) and 4-week moving average.
Measure: MAPE (mean absolute percentage error) on the last 12 weeks (test period).

Run: python forecast.py  -> prints results and saves forecast.png
"""
import os
import sqlite3
from datetime import timedelta

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "dressloop.db")
TEST_WEEKS = 12
FEATURES = ["lag1", "ma4", "prom", "toi", "december"]


def load_weekly(db_path=DB_PATH):
    con = sqlite3.connect(db_path)
    df = pd.read_sql_query(
        """SELECT created_at AS day FROM bookings
           UNION ALL
           SELECT request_date AS day FROM lost_requests""", con, parse_dates=["day"])
    con.close()
    df["n"] = 1
    weekly = df.set_index("day")["n"].resample("W-SUN").sum()
    weekly = weekly[(weekly.index >= "2025-12-07") & (weekly.index <= "2026-11-29")]
    return weekly.rename("requests").to_frame()


def flags(d):
    prom = 1 if (d.month == 4 and d.day >= 15) or d.month == 5 or (d.month == 6 and d.day <= 28) else 0
    toi = 1 if d.month in (6, 7, 8, 9) else 0
    dec = 1 if d.month == 12 else 0
    return prom, toi, dec


def add_features(df):
    df = df.copy()
    df["lag1"] = df["requests"].shift(1)
    df["ma4"] = df["requests"].shift(1).rolling(4, min_periods=1).mean()
    f = [flags(d) for d in df.index]
    df["prom"], df["toi"], df["december"] = zip(*f)
    return df.dropna()


def mape(actual, pred):
    a, p = np.array(actual, float), np.array(pred, float)
    return float(np.mean(np.abs(a - p) / a) * 100)


def run(db_path=DB_PATH, horizon=4):
    weekly = load_weekly(db_path)
    data = add_features(weekly)
    train, test = data.iloc[:-TEST_WEEKS], data.iloc[-TEST_WEEKS:].copy()

    model = LinearRegression().fit(train[FEATURES], train["requests"])
    test["naive"] = test["lag1"]
    test["moving_avg"] = test["ma4"].round(1)
    test["regression"] = model.predict(test[FEATURES]).round(0)

    results = pd.DataFrame({
        "method": ["Naive (same as last week)", "Moving average (4 weeks)", "Linear regression"],
        "MAPE_%": [round(mape(test["requests"], test[c]), 1) for c in ["naive", "moving_avg", "regression"]],
    })

    # retrain on all weeks and forecast the next weeks step by step
    model_all = LinearRegression().fit(data[FEATURES], data["requests"])
    history = list(weekly["requests"])
    last = data.index[-1]
    rows = []
    for i in range(1, horizon + 1):
        d = last + timedelta(weeks=i)
        prom, toi, dec = flags(d)
        x = pd.DataFrame([{"lag1": history[-1], "ma4": np.mean(history[-4:]),
                           "prom": prom, "toi": toi, "december": dec}])
        y = max(0, round(float(model_all.predict(x)[0])))
        rows.append({"week_ending": d.date(), "forecast_requests": y})
        history.append(y)
    coefs = {k: round(float(v), 2) for k, v in zip(FEATURES, model_all.coef_)}
    return weekly, test, results, pd.DataFrame(rows), coefs


if __name__ == "__main__":
    weekly, test, results, future, coefs = run()
    print("Test period (last 12 weeks):")
    print(test[["requests", "naive", "moving_avg", "regression"]].to_string())
    print("\nAccuracy (lower MAPE is better):")
    print(results.to_string(index=False))
    print("\nRegression coefficients:", coefs)
    print("\nForecast for the next 4 weeks:")
    print(future.to_string(index=False))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.figure(figsize=(9, 3.8))
    plt.plot(weekly.index, weekly["requests"], color="#555555", label="Actual requests")
    plt.plot(test.index, test["regression"], color="#d98fa6", linestyle="--", label="Regression (test)")
    plt.plot(pd.to_datetime(future["week_ending"]), future["forecast_requests"], color="#d98fa6",
             marker="o", label="Forecast")
    plt.title("Weekly rental requests: actual and forecast")
    plt.legend(frameon=False)
    plt.tight_layout()
    plt.savefig(os.path.join(BASE, "forecast.png"), dpi=150)
    print("\nSaved forecast.png")
