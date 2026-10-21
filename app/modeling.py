"""Predictions page: train a yes/no model on the loaded data, explain it in plain words, score every row,
and answer "what if" questions for one customer. Pure scikit-learn, no AI calls.

train(df, roles, target=None, exclude=()) -> (model_bundle, report)
predict_one(bundle, values) -> probability
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

MAX_TRAIN_ROWS = 50_000
MAX_LEVELS = 50          # text columns with more distinct values than this are left out (IDs, free text)


def _features(df: pd.DataFrame, target: str, exclude: set[str]) -> list[str]:
    out = []
    for c in df.columns:
        if c == target or c in exclude:
            continue
        s = df[c]
        if pd.api.types.is_datetime64_any_dtype(s):
            continue
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            if s.nunique() == len(s) and len(s) > 50:   # running number / ID
                continue
            out.append(c)
        elif s.nunique() <= MAX_LEVELS:
            out.append(c)
    return out


def _pipeline(df: pd.DataFrame, feats: list[str]):
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder

    num = [c for c in feats if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    cat = [c for c in feats if c not in num]
    pre = ColumnTransformer([
        ("num", SimpleImputer(strategy="median"), num),
        ("cat", Pipeline([("fill", SimpleImputer(strategy="constant", fill_value="(missing)")),
                          ("oh", OneHotEncoder(handle_unknown="ignore", min_frequency=20, sparse_output=False))]), cat),
    ])
    return Pipeline([("pre", pre), ("model", HistGradientBoostingClassifier(max_iter=200, learning_rate=0.08, random_state=42))]), num, cat


def _prep(df: pd.DataFrame, feats: list[str]) -> pd.DataFrame:
    X = df[feats].copy()
    for c in X.columns:
        if not pd.api.types.is_numeric_dtype(X[c]) or pd.api.types.is_bool_dtype(X[c]):
            X[c] = X[c].astype("string").astype(object).where(X[c].notna(), None)
    return X


def train(df: pd.DataFrame, roles: dict, target: str | None = None, positive=None, exclude=()) -> tuple[dict, dict]:
    from sklearn.inspection import permutation_importance
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split

    outcome = roles.get("outcome") or {}
    target = target or outcome.get("column")
    if not target or target not in df.columns:
        raise ValueError("Choose the yes/no column to predict.")
    if df[target].nunique(dropna=True) != 2:
        raise ValueError(f"`{target}` must have exactly two values (yes/no) to predict.")
    if positive is None:
        positive = outcome.get("positive") if outcome.get("column") == target else None
    vals = list(pd.unique(df[target].dropna()))
    positive = positive if positive is not None and str(positive) in map(str, vals) else sorted(vals, key=lambda v: (df[target] == v).sum())[0]
    leak = set(roles.get("leakage") or [])
    excluded = sorted((leak | set(exclude)) - {target})
    data = df[df[target].notna()]
    if len(data) > MAX_TRAIN_ROWS:
        data = data.sample(MAX_TRAIN_ROWS, random_state=42)
    y = (data[target].astype(str) == str(positive)).astype(int)
    if y.sum() < 20 or (1 - y).sum() < 20:
        raise ValueError("Too few rows of one of the two outcomes to learn from (need at least 20 of each).")
    feats = _features(data, target, set(excluded))
    if not feats:
        raise ValueError("No usable columns to learn from.")
    X = _prep(data, feats)
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=42, stratify=y)
    pipe, num, cat = _pipeline(data, feats)
    pipe.fit(Xtr, ytr)
    p = pipe.predict_proba(Xte)[:, 1]
    auc = float(roc_auc_score(yte, p))
    base = float(y.mean())

    order = np.argsort(-p)
    ys = yte.to_numpy()[order]
    total = ys.sum() or 1
    gains, cum = [], 0
    for i, part in enumerate(np.array_split(ys, 10), 1):
        cum += part.sum()
        gains.append({"decile": i, "rate": float(part.mean()) if len(part) else 0.0, "cum_share": float(cum / total)})
    top10 = gains[0]["rate"]

    sample = Xte.iloc[:3000]
    imp = permutation_importance(pipe, sample, yte.iloc[:3000], scoring="roc_auc", n_repeats=3, random_state=42)
    drivers = sorted(({"feature": f, "importance": max(0.0, float(m))} for f, m in zip(feats, imp.importances_mean)),
                     key=lambda d: -d["importance"])
    drv_total = sum(d["importance"] for d in drivers) or 1
    for d in drivers:
        d["share"] = d["importance"] / drv_total
        d["direction"] = _direction(data, y, d["feature"])

    defaults = {c: (float(data[c].median()) if c in num else str(data[c].mode().iat[0]) if data[c].notna().any() else None) for c in feats}
    options = {c: [str(v) for v in data[c].value_counts().index[:MAX_LEVELS]] for c in cat}
    ranges = {c: [float(data[c].quantile(0.01)), float(data[c].quantile(0.99))] for c in num}
    quality = "strong" if auc >= 0.8 else "useful" if auc >= 0.7 else "weak" if auc >= 0.6 else "not useful"
    report = {
        "target": target, "positive": str(positive), "rows": int(len(data)), "features": feats, "excluded": excluded,
        "base_rate": base, "auc": auc, "quality": quality, "top10_rate": top10, "lift_top10": top10 / base if base else None,
        "top30_share": gains[2]["cum_share"], "gains": gains, "drivers": drivers[:10],
        "inputs": {"numeric": {c: {"default": defaults[c], "range": ranges[c]} for c in num if c in [d["feature"] for d in drivers[:6]]},
                   "categorical": {c: {"default": defaults[c], "options": options[c]} for c in cat if c in [d["feature"] for d in drivers[:6]]}},
        "plain": _plain(target, positive, auc, base, top10, gains[2]["cum_share"], drivers[:3], quality),
    }
    bundle = {"pipe": pipe, "features": feats, "defaults": defaults, "num": num, "target": target, "positive": str(positive)}
    return bundle, _clean(report)


def _direction(data: pd.DataFrame, y: pd.Series, col: str) -> str:
    """A one-line plain description of which values go with the outcome."""
    s = data[col]
    if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s) and s.nunique() > 10:
        try:
            q = pd.qcut(s, 4, duplicates="drop")
            r = y.groupby(q, observed=True).mean()
            return "higher values → more likely" if r.iloc[-1] > r.iloc[0] else "lower values → more likely"
        except ValueError:
            return ""
    r = y.groupby(s.astype(str)).agg(["mean", "size"])
    r = r[r["size"] >= 30]
    return f"most likely when {col} = {r['mean'].idxmax()}" if len(r) >= 2 else ""


def _plain(target, positive, auc, base, top10, top30, drivers, quality) -> str:
    who = f"{target} = {positive}"
    names = ", ".join(d["feature"] for d in drivers)
    return (f"The model learned to spot rows likely to have {who} ({base:.0%} of rows overall). "
            f"Its quality is {quality}: it ranks a real {positive} above a non-{positive} {auc:.0%} of the time. "
            f"Among the 10% it scores highest, {top10:.0%} have {who}, and the top 30% hold {top30:.0%} of all of them. "
            f"The factors that matter most are {names}.")


def score(bundle: dict, df: pd.DataFrame) -> pd.Series:
    return pd.Series(bundle["pipe"].predict_proba(_prep(df, bundle["features"]))[:, 1], index=df.index)


def predict_one(bundle: dict, values: dict) -> float:
    row = {c: values.get(c, bundle["defaults"][c]) for c in bundle["features"]}
    for c in bundle["num"]:
        try:
            row[c] = float(row[c]) if row[c] is not None else None
        except (TypeError, ValueError):
            row[c] = bundle["defaults"][c]
    X = _prep(pd.DataFrame([row]), bundle["features"])
    return float(bundle["pipe"].predict_proba(X)[0, 1])


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if math.isnan(float(o)) or math.isinf(float(o)) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    return o
