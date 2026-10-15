"""Generate two small synthetic datasets for trying the app.

Run:  uv run python sample_data/make_samples.py
"""
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).parent
rng = np.random.default_rng(42)


def churn(n: int = 2000) -> pd.DataFrame:
    tenure = rng.integers(1, 72, n)
    contract = rng.choice(["Month-to-month", "One year", "Two year"], n, p=[0.55, 0.25, 0.20])
    internet = rng.choice(["Fiber", "DSL", "None"], n, p=[0.45, 0.35, 0.20])
    monthly = (
        np.where(internet == "Fiber", 80, np.where(internet == "DSL", 55, 25))
        + rng.normal(0, 8, n)
    ).round(2)
    support_calls = rng.poisson(np.where(contract == "Month-to-month", 2.2, 1.0))
    logit = (
        -0.8
        - 0.045 * tenure
        + 0.018 * (monthly - 55)
        + 0.35 * support_calls
        + np.where(contract == "Month-to-month", 1.1, np.where(contract == "One year", -0.3, -1.2))
    )
    churn_flag = rng.random(n) < 1 / (1 + np.exp(-logit))
    df = pd.DataFrame(
        {
            "customer_id": [f"C{100000 + i}" for i in range(n)],
            "signup_date": pd.Timestamp("2021-01-01") + pd.to_timedelta(rng.integers(0, 1400, n), "D"),
            "tenure_months": tenure,
            "contract": contract,
            "internet_service": internet,
            "monthly_charges": monthly,
            "support_calls": support_calls,
            "paperless_billing": rng.choice(["Yes", "No"], n, p=[0.6, 0.4]),
            "churn": np.where(churn_flag, "Yes", "No"),
        }
    )
    df.loc[rng.choice(n, 40, replace=False), "monthly_charges"] = np.nan  # a little mess
    return df


def sales(n: int = 1500) -> pd.DataFrame:
    dates = pd.Timestamp("2024-01-01") + pd.to_timedelta(rng.integers(0, 640, n), "D")
    region = rng.choice(["North", "South", "East", "West"], n, p=[0.3, 0.2, 0.3, 0.2])
    category = rng.choice(["Hardware", "Software", "Services"], n, p=[0.4, 0.35, 0.25])
    base = {"Hardware": 220, "Software": 90, "Services": 150}
    price = np.array([base[c] for c in category]) * rng.lognormal(0, 0.25, n)
    season = 1 + 0.25 * np.sin((dates.dayofyear.to_numpy() - 60) / 365 * 2 * np.pi)
    units = np.maximum(1, rng.poisson(6 * season)).astype(int)
    discount = rng.choice([0, 0.05, 0.1, 0.2], n, p=[0.5, 0.2, 0.2, 0.1])
    df = pd.DataFrame(
        {
            "order_date": dates,
            "region": region,
            "category": category,
            "units": units,
            "unit_price": price.round(2),
            "discount": discount,
        }
    )
    df["revenue"] = (df.units * df.unit_price * (1 - df.discount)).round(2)
    return df.sort_values("order_date").reset_index(drop=True)


if __name__ == "__main__":
    churn().to_csv(OUT / "telco_churn.csv", index=False)
    sales().to_csv(OUT / "retail_sales.csv", index=False)
    print("wrote telco_churn.csv and retail_sales.csv")
