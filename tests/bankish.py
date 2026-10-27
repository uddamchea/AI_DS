"""A synthetic bank-marketing-like table for workspace tests (same column names as UCI Bank Marketing)."""
import numpy as np
import pandas as pd


def bankish(n: int = 6000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    job = rng.choice(["student", "retired", "admin.", "blue-collar", "management", "services"], n, p=[.06, .08, .2, .3, .2, .16])
    campaign = np.clip(rng.geometric(0.4, n), 1, 40)
    pdays = np.where(rng.random(n) < 0.8, -1, rng.integers(1, 400, n))
    poutcome = np.where(pdays == -1, "unknown", rng.choice(["success", "failure", "other"], n))
    month = rng.choice(["may", "jun", "jul", "aug", "nov"], n)
    base = 0.08 + 0.2 * (job == "student") + 0.15 * (job == "retired") + 0.35 * (poutcome == "success") - 0.02 * np.minimum(campaign - 1, 3)
    y = rng.random(n) < np.clip(base, 0.01, 0.95)
    duration = np.where(y, rng.integers(300, 1500, n), rng.integers(10, 400, n))
    return pd.DataFrame({"age": rng.integers(18, 90, n), "job": job, "marital": rng.choice(["married", "single", "divorced"], n),
                         "balance": rng.normal(1500, 3000, n).round(), "contact": rng.choice(["cellular", "telephone", "unknown"], n),
                         "day": rng.integers(1, 31, n), "month": month, "duration": duration, "campaign": campaign,
                         "pdays": pdays, "previous": (pdays > 0).astype(int), "poutcome": poutcome,
                         "y": np.where(y, "yes", "no")})
