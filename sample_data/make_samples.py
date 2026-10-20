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


def campaigns(weeks: int = 52) -> pd.DataFrame:
    """Weekly campaign delivery and results by channel (synthetic, for trying the marketing agent)."""
    channels = {  # cpm, ctr, cvr, aov, viewable rate, invalid traffic rate
        "Paid Search": (22, 0.040, 0.060, 95, 0.92, 0.030),
        "Paid Social": (9.5, 0.011, 0.020, 70, 0.78, 0.045),
        "Display": (3.2, 0.0025, 0.008, 80, 0.62, 0.070),
        "CTV": (24, 0.0035, 0.004, 110, 0.97, 0.015),
        "Retail Media": (14, 0.020, 0.090, 60, 0.85, 0.020),
        "Email": (0, 0.025, 0.035, 85, np.nan, 0.0),
    }
    rows = []
    start = pd.Timestamp("2025-01-06")
    for w in range(weeks):
        season = 1 + 0.35 * np.sin((w - 36) / 52 * 2 * np.pi)  # holiday build-up
        for ch, (cpm, ctr, cvr, aov, view, ivt) in channels.items():
            for camp in rng.choice(["Spring Launch", "Always On", "Loyalty", "Holiday"], 2, replace=False):
                imps = int(rng.lognormal(12.4, 0.35) * (1.4 if ch in ("Paid Social", "Display") else 1) * season)
                spend = imps / 1000 * cpm * rng.normal(1, 0.08) if cpm else rng.uniform(300, 900)
                clicks = int(imps * ctr * rng.normal(1, 0.15))
                conv = int(clicks * cvr * season * rng.normal(1, 0.2))
                rows.append({
                    "week_start": start + pd.Timedelta(weeks=w), "campaign": camp, "channel": ch,
                    "spend": round(max(spend, 0), 2), "impressions": imps,
                    "viewable_impressions": int(imps * view * rng.normal(1, 0.03)) if view == view else np.nan,
                    "invalid_impressions": int(imps * ivt * rng.normal(1, 0.2)),
                    "clicks": max(clicks, 0), "conversions": max(conv, 0),
                    "revenue": round(max(conv, 0) * aov * rng.normal(1, 0.1), 2),
                })
    return pd.DataFrame(rows)


def survey(customers: pd.DataFrame) -> pd.DataFrame:
    """Customer survey keyed on customer_id: pairs with telco_churn.csv to show cross-file insights."""
    r = np.random.default_rng(7)
    sub = customers.sample(1500, random_state=7)
    churned = (sub["churn"] == "Yes").to_numpy()
    channel = np.where(r.random(len(sub)) < np.where(churned, 0.45, 0.06), "Price comparison site",
                       r.choice(["Search", "Social", "Referral", "Email"], len(sub), p=[0.35, 0.25, 0.2, 0.2]))
    nps = np.clip(np.round(r.normal(np.where(churned, 5.5, 8), 2)), 0, 10).astype(int)
    out = pd.DataFrame({"customer_id": sub["customer_id"].to_numpy(), "acquisition_channel": channel,
                        "satisfaction_0_10": nps, "would_recommend": np.where(nps >= 9, "Promoter", np.where(nps >= 7, "Passive", "Detractor")),
                        "survey_date": pd.Timestamp("2024-06-01") + pd.to_timedelta(r.integers(0, 120, len(sub)), "D")})
    extra = pd.DataFrame({"customer_id": [f"C9{i:05d}" for i in range(100)], "acquisition_channel": r.choice(["Search", "Social"], 100),
                          "satisfaction_0_10": r.integers(0, 11, 100), "would_recommend": "Passive",
                          "survey_date": pd.Timestamp("2024-07-01")})   # respondents not in the churn file
    return pd.concat([out, extra], ignore_index=True)


if __name__ == "__main__":
    c = churn()
    c.to_csv(OUT / "telco_churn.csv", index=False)
    sales().to_csv(OUT / "retail_sales.csv", index=False)
    campaigns().to_csv(OUT / "marketing_campaigns.csv", index=False)
    survey(c).to_csv(OUT / "customer_survey.csv", index=False)
    print("wrote telco_churn.csv, retail_sales.csv, marketing_campaigns.csv and customer_survey.csv")
