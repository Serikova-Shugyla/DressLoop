"""
AI proof of concept: weekly demand forecast for the dress rental.

Data:    all rental requests per week = bookings + lost requests (by request date),
         the last 52 full weeks before today, from dressloop.db (new web and showroom
         orders are included automatically, so the model is retrained on live data)
Method:  supervised machine learning - linear regression (scikit-learn).
         Features: requests last week, average of last 4 weeks, prom season flag,
         toi season flag (June - September), December flag (corporate parties).
Baselines: naive (next week = last week) and 4-week moving average.
Measure: MAPE (mean absolute percentage error) on the last 12 weeks (test period).

Run: python forecast.py  -> prints results and saves forecast.png
"""
import os
import sqlite3
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE, "dressloop.db")
TEST_WEEKS = 12
FEATURES = ["lag1", "ma4", "prom", "toi", "december"]


def data_shift(db_path=DB_PATH):
    """Days the demo data was moved forward (see dressloop_final.roll_dates); 0 for real data."""
    con = sqlite3.connect(db_path)
    try:
        row = con.execute("SELECT value FROM meta WHERE key='shift_days'").fetchone()
        return int(row[0]) if row else 0
    except sqlite3.OperationalError:
        return 0
    finally:
        con.close()


def load_weekly(db_path=DB_PATH):
    """Requests per 7-day period. Periods end on the same weekday as the original data calendar,
    so moving the demo data forward does not cut weeks in a different place."""
    shift = data_shift(db_path)
    con = sqlite3.connect(db_path)
    df = pd.read_sql_query(
        """SELECT created_at AS day FROM bookings
           UNION ALL
           SELECT request_date AS day FROM lost_requests""", con, parse_dates=["day"])
    con.close()
    df["n"] = 1
    end_wd = (6 + shift) % 7                                   # 6 = Sunday when there is no shift
    rule = "W-" + ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"][end_wd]
    weekly = df.set_index("day")["n"].resample(rule).sum()
    t = date.today()
    last_end = t - timedelta(days=((t.weekday() - end_wd) % 7) or 7)   # last full period before today
    first = last_end - timedelta(weeks=51)
    weekly = weekly[(weekly.index >= pd.Timestamp(first)) & (weekly.index <= pd.Timestamp(last_end))]
    return weekly.rename("requests").to_frame()


SHIFT = 0   # set in run(): season flags use the original calendar of the demo data


def flags(d):
    d = d - timedelta(days=SHIFT)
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
    m = a > 0                                                  # skip weeks with zero requests
    return float(np.mean(np.abs(a[m] - p[m]) / a[m]) * 100)


def run(db_path=DB_PATH, horizon=4):
    global SHIFT
    SHIFT = data_shift(db_path)
    weekly = load_weekly(db_path)
    data = add_features(weekly)
    train, test = data.iloc[:-TEST_WEEKS], data.iloc[-TEST_WEEKS:].copy()

    model = LinearRegression().fit(train[FEATURES], train["requests"])
    test["naive"] = test["lag1"]  # baseline 1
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


def next_weeks_total(db_path=DB_PATH, horizon=4):
    """Forecast of all rental requests for the next `horizon` weeks (used by the reorder suggestion)."""
    _, _, _, future, _ = run(db_path, horizon)
    return int(future["forecast_requests"].sum())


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
