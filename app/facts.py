"""Facts layer: every number the workspace pages show, computed once per dataset with no AI calls.

build_facts(df, name) -> dict (schema in docs/WORKSPACE_DESIGN.md section 4.3)
plan(facts, params)   -> contact plan for the Contact planner page

Two dataset kinds are recognised:
- "customer_outcome": one row per contacted customer with a yes/no outcome (the bank file).
- "metric": no yes/no outcome; one main number (purchase amount, revenue...) tracked by total and average.
- "campaign_performance": rows of spend / impressions / clicks / conversions (the campaigns sample).
"""
from __future__ import annotations

import hashlib
import math
import re
import time
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .profiler import column_kind, guess_target, profile_dataframe

VERSION = 1
MIN_SEGMENT = 200          # rows; smaller segments are kept but marked "small"
MIN_SEGMENT_CONV = 20
MIN_FATIGUE_CELL = 100
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
POSITIVE = {"yes", "y", "true", "1", "1.0", "subscribed", "converted", "churn", "churned", "positive"}

_LEAK = re.compile(r"duration|call_?len|talk_?time|call_?seconds", re.I)
_CONTACTS = re.compile(r"^(campaign|contacts?|n_?contacts|calls?|touch(es|points)?|attempts?)$", re.I)
_RECENCY = re.compile(r"pdays|days_?since|recency", re.I)
_PRIOR = re.compile(r"poutcome|prev\w*_?outcome", re.I)
_CHANNEL = re.compile(r"^(contact|channel|medium|source)$", re.I)


# ---------------------------------------------------------------- statistics

def wilson(k: float, n: float, z: float = 1.96) -> list[float]:
    """95% Wilson score interval for a proportion."""
    if n <= 0:
        return [0.0, 0.0]
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [max(0.0, mid - half), min(1.0, mid + half)]


def _rate_row(sid: str, value, y: pd.Series, overall: float, total_conv: float) -> dict:
    n, k = int(len(y)), int(y.sum())
    rate = k / n if n else 0.0
    return {"id": sid, "value": str(value), "n": n, "conversions": k, "rate": rate, "ci": wilson(k, n),
            "lift": rate / overall if overall else None, "share_conv": k / total_conv if total_conv else 0.0,
            "small": n < MIN_SEGMENT or k < MIN_SEGMENT_CONV}


def _num(x):
    if x is None:
        return None
    x = float(x)
    return None if math.isnan(x) or math.isinf(x) else x


# ---------------------------------------------------------------- roles

def _positive_value(s: pd.Series):
    vals = list(pd.unique(s.dropna()))
    for v in vals:
        if str(v).strip().lower() in POSITIVE:
            return v
    counts = s.value_counts()
    return counts.index[-1] if len(counts) else None   # minority class


def detect_roles(df: pd.DataFrame, profile: dict | None = None) -> dict:
    profile = profile or profile_dataframe(df, "data")
    cols = list(df.columns)
    num = {c for c in cols if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])}
    lower = {c: c.lower() for c in cols}
    roles: dict = {}

    def pick(rx, pool):
        return next((c for c in cols if c in pool and rx.search(c)), None)

    spend = next((c for c in cols if lower[c] in ("spend", "cost", "media_cost", "amount_spent") and c in num), None)
    if spend and any(lower[c] in ("clicks", "impressions", "conversions") for c in cols):
        roles["kind"] = "campaign_performance"
        for key in ("impressions", "viewable_impressions", "invalid_impressions", "clicks", "conversions", "revenue"):
            names = ("revenue", "conversion_value", "conv_value", "sales", "purchase_value", "value") if key == "revenue" else (key,)
            c = next((c for n in names for c in cols if lower[c] == n and c in num), None)
            if c:
                roles[key] = c
        roles["spend"] = spend
        roles["segment_candidates"] = [c for c in cols if c not in num and 1 < df[c].nunique() <= 30]
        roles["date"] = next((c for c in cols if pd.api.types.is_datetime64_any_dtype(df[c])
                              or re.search(r"date|week|day|month", c, re.I)), None)
        return roles

    roles["kind"] = "customer_outcome"
    target = guess_target(profile)
    if target and df[target].nunique() == 2:
        roles["outcome"] = {"column": target, "positive": _py(_positive_value(df[target]))}
    else:   # a combined table: "this lead appears in the deals / orders file" is the conversion
        won = [c for c in cols if c.startswith("in_") and re.search(r"deal|won|closed|order|purchase|subscri|convert|sign_?up|customer|sale", c, re.I)
               and set(df[c].astype(str).unique()) == {"yes", "no"}]   # everyone "yes" is not an outcome
        if won:
            roles["outcome"] = {"column": won[0], "positive": "yes"}
    roles["contacts"] = pick(_CONTACTS, num)
    roles["recency"] = pick(_RECENCY, num)
    roles["prior_outcome"] = pick(_PRIOR, set(cols) - num)
    roles["channel"] = pick(_CHANNEL, set(cols) - num)
    out_col = roles.get("outcome", {}).get("column")
    leak = [c for c in cols if c in num and _LEAK.search(c)]
    if out_col and out_col.startswith("in_"):   # joined columns that only exist for converted rows leak the outcome
        pos = df[out_col].astype(str) == "yes"
        for c in cols:
            if c == out_col or c in leak or not pos.any() or pos.all():
                continue
            neg_vals, pos_vals = df.loc[~pos, c], df.loc[pos, c]
            only_pos_flag = c.startswith("in_") and set(neg_vals.astype(str).unique()) <= {"no"}
            if only_pos_flag or ((neg_vals.notna().mean() < 0.05 or neg_vals.nunique(dropna=True) <= 1) and pos_vals.nunique(dropna=True) > 1):
                leak.append(c)
    roles["leakage"] = leak
    ids = [c for c in cols if df[c].nunique() == len(df) and len(df) > 50]
    roles["id"] = ids[0] if ids else None
    month = next((c for c in cols if lower[c] in ("month", "mon")), None)
    dt = next((c for c in cols if pd.api.types.is_datetime64_any_dtype(df[c])), None) or next(
        (c for c in cols if pd.api.types.is_string_dtype(df[c]) and re.search(r"date|time|_at$", c, re.I)
         and pd.to_datetime(df[c].head(200), errors="coerce").notna().mean() > 0.9), None)
    roles["date"] = dt or month
    skip = {out_col, roles["contacts"], roles["recency"], roles["id"], *leak, None}
    cands = []
    for c in cols:
        if c in skip or c == dt or lower[c] in ("day", "dow", "date"):
            continue
        k = column_kind(df[c])
        if c not in num and 1 < df[c].nunique() <= 30:
            cands.append(c)
        elif c in num and df[c].nunique() > 10 and k != "datetime":
            cands.append(c)
    roles["segment_candidates"] = cands
    return roles


def _py(v):
    return v.item() if hasattr(v, "item") else v


# ---------------------------------------------------------------- helpers

def _segment_series(df: pd.DataFrame, col: str) -> pd.Series:
    s = df[col]
    if pd.api.types.is_numeric_dtype(s) and s.nunique() > 10:
        try:
            b = pd.qcut(s, 5, duplicates="drop")
        except ValueError:
            return s.astype(str)
        return b.map(lambda iv: f"{_fmt_edge(iv.left)} to {_fmt_edge(iv.right)}" if isinstance(iv, pd.Interval) else "missing").astype(str)
    return s.astype(str)


# ---------------------------------------------------------------- customer value

# purchase-amount columns, best first (joined summaries like `payments_total_payment_value` match too)
_VALUE = [r"total_payment_value|payment_value", r"revenue|sales|order_value|purchase_amount|purchase_value|amount_spent|monetary",
          r"total_?charges|lifetime_value|ltv|clv", r"amount|purchase|spend|value|price|charges|total"]
_VALUE_NOT = re.compile(r"_id$|^id$|zip|prefix|code|count|share|rate|score|age$|_avg_|lat|lng|lon", re.I)
_CHANNEL_LIKE = re.compile(r"channel|origin|source|medium|campaign|contact|acquisition|referr|utm", re.I)
_DEMO_LIKE = re.compile(r"age|gender|sex|income|education|job|occupation|marital|state|region|city|country|location|segment|tier|business", re.I)


def _value_column(df: pd.DataFrame, roles: dict) -> str | None:
    num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
           and not _VALUE_NOT.search(c) and c != roles.get("id")]
    for rx in _VALUE:
        for c in num:
            s = pd.to_numeric(df[c], errors="coerce")
            if re.search(rx, c, re.I) and s.notna().mean() > 0.05 and (s.dropna() >= 0).mean() > 0.95 and s.sum() > 0:
                return c
    return None


def _part_of(df: pd.DataFrame, c: str, v: pd.Series) -> bool:
    """A number the main figure is built from (units, unit price for revenue): splitting by it says nothing new."""
    if not pd.api.types.is_numeric_dtype(df[c]) or pd.api.types.is_bool_dtype(df[c]) \
            or not re.search(r"unit|qty|quantity|price|discount|tax|freight|shipping", c, re.I):
        return False
    r = pd.to_numeric(df[c], errors="coerce").corr(v)
    return bool(r == r and abs(r) > 0.5)


def _value_rows(seg: pd.Series, v: pd.Series, total: float, min_n: int) -> list[dict]:
    rows = []
    for key, g in v.groupby(seg, observed=True):
        n = int(len(g))
        rows.append({"value": str(key), "n": n, "total": float(g.sum()), "share": float(g.sum() / total) if total else 0.0,
                     "avg": float(g.sum() / n) if n else 0.0, "buyers": float((g > 0).mean()), "small": n < min_n})
    return sorted(rows, key=lambda r: -r["total"])


def value_breakdown(df: pd.DataFrame, roles: dict) -> dict | None:
    """Which groups bring the most purchase value: totals and value per customer by every trait,
    a channel x demographic view, and the top spending groups in plain words."""
    col = _value_column(df, roles)
    if not col or len(df) < 30:
        return None
    v = pd.to_numeric(df[col], errors="coerce").fillna(0)
    total, n = float(v.sum()), len(df)
    avg = total / n
    min_n = min(MIN_SEGMENT, max(30, int(n * 0.02)))
    dims = [c for c in roles.get("segment_candidates", []) if c != col and not _VALUE_NOT.search(c)
            and not c.startswith("in_") and not _part_of(df, c, v)
            and not (pd.api.types.is_numeric_dtype(df[c]) and _RESULT_LIKE.search(c))] or [c for c in roles.get("segment_candidates", []) if c != col]
    out = {d: _value_rows(_segment_series(df, d), v, total, min_n) for d in dims}
    out = {d: r for d, r in out.items() if sum(not x["small"] for x in r) >= 2}
    if not out:
        return None

    def spread(d):
        ok = [r["avg"] for r in out[d] if not r["small"]]
        return (max(ok) - min(ok)) / avg if avg else 0

    order = sorted(out, key=lambda d: -spread(d))
    channel = next((d for d in order if _CHANNEL_LIKE.search(d)), None)
    demo = next((d for d in order if d != channel and _DEMO_LIKE.search(d)), None) or next((d for d in order if d != channel), None)
    cross = []
    if channel and demo:
        both = _segment_series(df, channel) + " · " + _segment_series(df, demo)
        for r in _value_rows(both, v, total, min_n):
            a, b = r["value"].split(" · ", 1)
            cross.append({**r, "channel": a, "demo": b})
    groups = [{**r, "dim": d} for d in out for r in out[d] if not r["small"]]
    groups += [{**r, "dim": f"{channel} × {demo}"} for r in cross if not r["small"]]
    top = sorted(groups, key=lambda r: -r["avg"])[:5]
    label = col.replace("_", " ")
    summary = []
    if channel:
        best = next(r for r in out[channel] if not r["small"])
        rich = max((r for r in out[channel] if not r["small"]), key=lambda r: r["avg"])
        summary.append(f"{best['value']} brings the most {label} overall ({best['share']:.0%} of the total).")
        if rich["value"] != best["value"]:
            summary.append(f"{rich['value']} brings the most valuable customers: {rich['avg']:,.0f} each, {rich['avg'] / avg:.1f}× the average of {avg:,.0f}.")
        else:
            summary.append(f"Its customers are also worth the most: {rich['avg']:,.0f} each against {avg:,.0f} on average.")
    if demo:
        d = max((r for r in out[demo] if not r["small"]), key=lambda r: r["avg"])
        if d["avg"] >= avg * 1.1:
            summary.append(f"By {demo.replace('_', ' ')}, {d['value']} spends the most per customer ({d['avg']:,.0f}, {d['avg'] / avg:.1f}× average).")
        else:
            summary.append(f"{demo.replace('_', ' ').capitalize()} makes little difference: no group spends more than 10% above average.")
    if cross:
        c = max((r for r in cross if not r["small"]), key=lambda r: r["avg"], default=None)
        if c:
            summary.append(f"The richest combination is {c['channel']} customers in {c['demo']}: {c['avg']:,.0f} each from {c['n']:,} customers.")
    return {"column": col, "label": label, "total": total, "per_customer": avg, "customers": n, "dims": out,
            "order": order, "channel": channel, "demo": demo, "cross": cross, "top": top, "summary": summary}


def _fmt_edge(x: float) -> str:
    if abs(x) >= 10 or float(x).is_integer() or abs(x - round(x)) < 0.05:
        return f"{round(x) + 0:,.0f}"   # "+ 0" turns -0 into 0
    return f"{x:.1f}"


def _period(df: pd.DataFrame, col: str | None) -> tuple[pd.Series | None, dict]:
    if not col:
        return None, {"label": f"{len(df):,} rows (no dates)", "has_year": False}
    s = df[col]
    low = s.astype(str).str.lower().str[:3]
    if not pd.api.types.is_datetime64_any_dtype(s) and low.isin(MONTHS).mean() > 0.9:
        present = [m for m in MONTHS if m in set(low)]
        cat = pd.Categorical(low, categories=present, ordered=True)
        return pd.Series(cat, index=df.index), {"from": present[0], "to": present[-1], "has_year": False,
                                                "label": f"{present[0].title()}–{present[-1].title()} (year not in data)"}
    d = pd.to_datetime(s, errors="coerce", format="mixed") if not pd.api.types.is_datetime64_any_dtype(s) else s
    if d.notna().mean() >= 0.5:   # rows without a date are simply left out of the trend
        per = d.dt.to_period("M").astype(str).where(d.notna())
        lo, hi = d.min(), d.max()
        return per, {"from": str(lo.date()), "to": str(hi.date()), "has_year": True,
                     "label": f"{lo:%b %Y} – {hi:%b %Y}"}
    return None, {"label": f"{len(df):,} rows", "has_year": False}


# ---------------------------------------------------------------- customer outcome

def _model(df: pd.DataFrame, y: pd.Series, roles: dict) -> dict | None:
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split

    excluded = list(roles.get("leakage") or []) + ([roles["id"]] if roles.get("id") else [])
    feats = [c for c in df.columns if c not in excluded and c != roles["outcome"]["column"]
             and (pd.api.types.is_numeric_dtype(df[c]) or df[c].nunique() <= 50)]
    if not feats or y.nunique() < 2 or y.sum() < 20:
        return None
    X = df[feats]
    if len(X) > 20000:
        X = X.sample(20000, random_state=0)
    yy = y.loc[X.index].astype(int)
    Xd = pd.get_dummies(X, dummy_na=False).astype(float)
    Xtr, Xte, ytr, yte = train_test_split(Xd, yy, test_size=0.25, random_state=0, stratify=yy, shuffle=True)
    m = HistGradientBoostingClassifier(max_iter=100, random_state=0).fit(Xtr, ytr)
    p = m.predict_proba(Xte)[:, 1]
    auc = float(roc_auc_score(yte, p))
    # rough AUC interval (Hanley & McNeil)
    n1, n0 = int(yte.sum()), int(len(yte) - yte.sum())
    q1, q2 = auc / (2 - auc), 2 * auc * auc / (1 + auc)
    se = math.sqrt(max(0.0, (auc * (1 - auc) + (n1 - 1) * (q1 - auc ** 2) + (n0 - 1) * (q2 - auc ** 2)) / max(1, n1 * n0)))
    order = np.argsort(-p)
    ys = yte.to_numpy()[order]
    deciles = np.array_split(ys, 10)
    total = ys.sum() or 1
    cum, gains = 0, []
    for i, d in enumerate(deciles, 1):
        cum += d.sum()
        gains.append({"decile": i, "rate": float(d.mean()) if len(d) else 0.0, "cum_share_conv": float(cum / total)})
    # importance: drop in AUC when a whole original column is shuffled (cheap, on the test set)
    rng = np.random.default_rng(0)
    imp = []
    if len(Xte) > 3000:
        Xte, yte, p = Xte.iloc[:3000], yte.iloc[:3000], p[:3000]
        auc_sub = float(roc_auc_score(yte, p))
    else:
        auc_sub = auc
    Xte_np = Xte.copy()
    for c in feats:
        cs = [k for k in Xd.columns if k == c or k.startswith(c + "_")]
        if not cs:
            continue
        Xs = Xte_np.copy()
        perm = rng.permutation(len(Xs))
        Xs[cs] = Xs[cs].to_numpy()[perm]
        imp.append({"feature": c, "importance": max(0.0, auc_sub - float(roc_auc_score(yte, m.predict_proba(Xs)[:, 1])))})
    imp.sort(key=lambda r: -r["importance"])
    return {"type": "gradient_boosting", "excluded": excluded, "auc": auc,
            "auc_ci": [max(0.5, auc - 1.96 * se), min(1.0, auc + 1.96 * se)], "gains": gains,
            "top_drivers": imp[:6], "rows_used": int(len(X))}


def _single_auc(x: pd.Series, y: pd.Series) -> float | None:
    from sklearn.metrics import roc_auc_score
    x = pd.to_numeric(x, errors="coerce")
    ok = x.notna()
    if ok.sum() < 50 or y[ok].nunique() < 2:
        return None
    a = float(roc_auc_score(y[ok].astype(int), x[ok]))
    return max(a, 1 - a)


# other outcome/volume numbers: splitting revenue by them only says "bigger campaigns earn more"
_RESULT_LIKE = re.compile(r"impression|click|lead|conversion|roi$|roas|^roi|cost|spend|revenue|sales|profit|margin|engagement|"
                          r"rate$|ctr|cpa|cpc|cpm|score|views|reach|orders|units|quantity|qty", re.I)
_MONEY = re.compile(r"revenue|sales|amount|price|payment|value|spend|charge|cost|income|salary|profit|margin|ltv|clv", re.I)


def _metric_column(df: pd.DataFrame, roles: dict) -> str | None:
    """No yes/no outcome: the number a marketer would track (purchase amount first, else the most varied measure)."""
    col = _value_column(df, roles)
    if col:
        return col
    best, spread = None, 0.0
    for c in df.columns:
        s = pd.to_numeric(df[c], errors="coerce") if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c]) else None
        if s is None or c == roles.get("id") or _VALUE_NOT.search(c) or s.nunique() <= 10 or s.notna().mean() < 0.5:
            continue
        m = abs(float(s.mean()))
        cv = float(s.std() / m) if m else 0.0
        if cv > spread:
            best, spread = c, cv
    return best


def _metric_facts(df: pd.DataFrame, roles: dict, meta: dict, col: str) -> dict:
    """Facts for data without a yes/no result: totals and averages of one main number, by period and by group.
    Rows use the same shape as the rate pages ("rate" holds the group's average, "conversions" its total)."""
    v = pd.to_numeric(df[col], errors="coerce")
    n, total = len(df), float(v.sum())
    avg = float(v.mean()) if v.notna().any() else 0.0
    sd = float(v.std()) if v.notna().sum() > 1 else 0.0
    label = re.sub(r"\s*\d+\s+\d+$", "", col.replace("_", " ")).strip() or col   # "satisfaction_0_10" -> "satisfaction"
    if not label.isupper():   # "Revenue" reads "the overall revenue" mid-sentence; acronyms (ROI) stay
        label = label.lower()
    fmt_ = "money" if _MONEY.search(col) else "num1"
    meta["metric"] = {"column": col, "label": label, "format": fmt_}
    meta["kind"] = "metric"
    meta["outcome_word"] = label
    min_n = min(MIN_SEGMENT, max(30, int(n * 0.02)))

    def ci(x: pd.Series):
        x = x.dropna()
        if len(x) < 2:
            return None
        h = 1.96 * float(x.std()) / math.sqrt(len(x))
        return [float(x.mean()) - h, float(x.mean()) + h]

    f: dict = {"kpis": [
        {"id": "customers", "label": "Records", "value": n, "format": "int", "source": f"rows in {meta['dataset']}"},
        {"id": "conversion_rate", "label": f"Average {label}", "value": avg, "ci": ci(v), "format": fmt_, "source": f"mean of {col}"},
        *([{"id": "conversions", "label": f"Total {label}", "value": total, "format": fmt_, "source": f"sum of {col}"}]
          if fmt_ == "money" else []),   # a total of ratings or scores means nothing
        {"id": "median", "label": f"Median {label}", "value": float(v.median()) if v.notna().any() else 0.0, "format": fmt_,
         "source": f"middle value of {col}; typical spread (standard deviation) {sd:,.2f}"},
    ], "segments": {}, "alerts": []}

    per, info = _period(df, roles.get("date"))
    meta["period"] = info
    if per is not None:
        pts = [{"period": str(p), "n": int(len(g)), "rate": float(g.mean()), "ci": ci(g), "total": float(g.sum())}
               for p, g in v.groupby(per, observed=True) if g.notna().any()]
        f["trend"] = {"by": "month", "points": pts}
        big = [p for p in pts if p["n"] >= 30]
        if len(big) >= 3 and avg and big[-1]["rate"] < 0.8 * sum(p["rate"] for p in big[:-1]) / (len(big) - 1):
            f["alerts"].append({"id": f"trend:{big[-1]['period']}", "severity": "medium", "kind": "trend",
                                "title": f"Average {label} dropped in {big[-1]['period']}",
                                "why": "The latest period is more than 20% below the earlier average.",
                                "evidence": {"latest": big[-1]["rate"]}, "fact_refs": ["trend"]})

    for c in roles.get("segment_candidates", []):
        if c == col or _part_of(df, c, v) or (pd.api.types.is_numeric_dtype(df[c]) and _RESULT_LIKE.search(c)):
            continue
        seg = _segment_series(df, c)
        rows = []
        for val, g in v.groupby(seg, observed=True):
            k = len(g)
            ga = float(g.mean()) if g.notna().any() else 0.0
            rows.append({"id": f"{c}={val}", "value": str(val), "n": int(k), "conversions": float(g.sum()), "rate": ga, "ci": ci(g),
                         "lift": ga / avg if avg else None, "share_conv": float(g.sum() / total) if total else 0.0, "small": k < min_n})
        if sum(not r["small"] for r in rows) >= 2:
            f["segments"][c] = sorted(rows, key=lambda r: -r["rate"])
    cats = [c for c in f["segments"] if not pd.api.types.is_numeric_dtype(df[c])]
    groups = [(c, r) for c, rows in f["segments"].items() if c in cats or not cats   # alerts about traits first
              for r in rows if not r["small"] and r["lift"] is not None]
    for c, r in sorted(groups, key=lambda t: -abs(t[1]["lift"] - 1))[:6]:
        if abs(r["lift"] - 1) < 0.25:
            break
        hi = r["lift"] > 1
        f["alerts"].append({"id": f"segment:{r['id']}", "severity": "info" if hi else "medium", "kind": "segment",
                            "title": f"{c} = {r['value']} averages {r['lift']:.1f}× the overall {label}" if hi
                            else f"{c} = {r['value']} averages well below the overall {label} ({r['lift']:.1f}×)",
                            "why": f"{r['n']:,} records.", "evidence": {"lift": r["lift"]}, "fact_refs": [f"segments.{c}.{r['id']}"]})
    return f


def _customer_facts(df: pd.DataFrame, roles: dict, meta: dict) -> dict:
    oc = roles["outcome"]["column"]
    y = (df[oc].astype(str) == str(roles["outcome"]["positive"])).astype(int)
    n, k = len(df), int(y.sum())
    overall = k / n if n else 0.0
    f: dict = {"kpis": [], "segments": {}, "alerts": []}
    churn = bool(re.search(r"churn|cancel|lapse|attrit", oc, re.I))
    word = "Churn" if churn else "Conversion"
    meta["outcome_word"] = word.lower()
    f["kpis"].append({"id": "customers", "label": "Customers" if churn else "Customers contacted", "value": n, "format": "int",
                      "source": f"rows in {meta['dataset']}"})
    f["kpis"].append({"id": "conversion_rate", "label": f"{word} rate", "value": overall, "ci": wilson(k, n),
                      "format": "pct", "source": f"rows where {oc} = {roles['outcome']['positive']} ÷ rows"})
    f["kpis"].append({"id": "conversions", "label": "Churned customers" if churn else "Conversions", "value": k, "format": "int",
                      "source": f"rows where {oc} = {roles['outcome']['positive']}"})
    cc = roles.get("contacts")
    if cc:
        c = pd.to_numeric(df[cc], errors="coerce")
        f["kpis"].append({"id": "contacts_per_customer", "label": "Contacts per customer", "value": float(c.mean()),
                          "format": "num1", "source": f"mean of {cc}",
                          "detail": f"median {c.median():g} · max {c.max():g}"})

    per, info = _period(df, roles.get("date"))
    meta["period"] = info
    if per is not None:
        pts = []
        for p, g in y.groupby(per, observed=True):
            pts.append({"period": str(p), "n": int(len(g)), "rate": float(g.mean()), "ci": wilson(g.sum(), len(g))})
        f["trend"] = {"by": "month", "points": pts}

    for col in roles.get("segment_candidates", []):
        seg = _segment_series(df, col)
        rows = [_rate_row(f"{col}={v}", v, g, overall, k) for v, g in y.groupby(seg, observed=True)]
        rows.sort(key=lambda r: -r["rate"])
        f["segments"][col] = rows

    if cc:
        c = pd.to_numeric(df[cc], errors="coerce").clip(upper=10).fillna(1).astype(int)
        overall_curve = [{"k": int(kk), "n": int(len(g)), "rate": float(g.mean()), "ci": wilson(g.sum(), len(g))}
                         for kk, g in y.groupby(c) if len(g) >= 30]
        drop_after = None
        if overall_curve:
            r1 = overall_curve[0]["rate"]
            for pt in overall_curve[1:]:
                if pt["n"] >= MIN_SEGMENT and pt["rate"] < r1 / 2:
                    drop_after = pt["k"] - 1
                    break
        by_seg = {}
        for col in roles.get("segment_candidates", []):   # per group, for the Campaign planner
            seg = _segment_series(df, col)
            for v, idx in seg.groupby(seg, observed=True).groups.items():
                if len(idx) < MIN_SEGMENT:
                    continue
                yy, kk = y.loc[idx], c.loc[idx]
                by_seg[f"{col}={v}"] = [{"k": int(k), "n": int(len(g)), "rate": float(g.mean()), "ci": wilson(g.sum(), len(g))}
                                        for k, g in yy.groupby(kk) if len(g) >= 30]
        f["fatigue"] = {"column": cc, "overall": overall_curve, "drop_after": drop_after, "capped_at": 10, "by_segment": by_seg}
    if roles.get("prior_outcome"):
        pc = roles["prior_outcome"]
        f["prior"] = {"column": pc, "table": [
            {"value": str(v), "n": int(len(g)), "rate": float(g.mean()), "ci": wilson(g.sum(), len(g))}
            for v, g in y.groupby(df[pc].astype(str))]}

    # leakage by name or near-perfect single-column separation
    for col in df.columns:
        if col == oc or col in (roles.get("leakage") or []) or not pd.api.types.is_numeric_dtype(df[col]):
            continue
        a = _single_auc(df[col], y)
        if a and a > 0.95:
            roles["leakage"].append(col)
    leak_auc = {c: _single_auc(df[c], y) for c in roles.get("leakage") or []}
    try:
        f["model"] = _model(df, y, roles)
    except Exception as e:  # noqa: BLE001 - a model failure must not block the pages
        f["model"] = {"error": str(e)}
    f["quality"] = _quality(df, roles)
    f["alerts"] = _customer_alerts(f, roles, overall, leak_auc)
    if churn:   # for churn a high rate is the risk, a low rate the good news
        for a in f["alerts"]:
            a["title"] = a["title"].replace("converts", "churns").replace("Conversion", "Churn")
            if a["id"].startswith("segment_high:"):
                a["severity"], a["kind"] = "medium", "risk"
            elif a["id"].startswith("segment_low:"):
                a["severity"], a["kind"] = "info", "opportunity"
        f["alerts"].sort(key=lambda a: {"high": 0, "medium": 1, "info": 2}[a["severity"]])
    return f


def _quality(df: pd.DataFrame, roles: dict) -> dict:
    q = {"missing": {c: float(v) for c, v in df.isna().mean().items() if v > 0}, "sentinels": {}, "unknown_levels": {}}
    rc = roles.get("recency")
    if rc:
        for s in (-1, 999):
            share = float((df[rc] == s).mean())
            if share > 0:
                q["sentinels"][rc] = {"value": s, "share": share}
    for c in df.columns:
        if pd.api.types.is_string_dtype(df[c]):
            share = float(df[c].astype(str).str.lower().eq("unknown").mean())
            if share > 0:
                q["unknown_levels"][c] = share
    return q


def _customer_alerts(f: dict, roles: dict, overall: float, leak_auc: dict) -> list[dict]:
    out = []
    leaks = roles.get("leakage") or []
    if len(leaks) > 3:   # usually columns joined from the file that defines the outcome: one alert, not many
        out.append({"id": "leakage:joined", "severity": "high", "kind": "data",
                    "title": f"{len(leaks)} columns are only known after the outcome",
                    "why": (f"For example {', '.join(leaks[:4])}: they are filled in only for converted rows, so they would "
                            "make any prediction look perfect. They are left out of segments, the model and the planner."),
                    "evidence": {"columns": leaks}, "fact_refs": ["meta.roles.leakage"]})
        leaks = []
    for c in leaks:
        a = leak_auc.get(c)
        out.append({"id": f"leakage:{c}", "severity": "high", "kind": "data",
                    "title": f"`{c}` would leak into a who-to-contact model",
                    "why": (f"It is only known after the contact, and on its own it separates outcomes"
                            + (f" (AUC {a:.2f})." if a else ".") + " It is left out of the model and the planner."),
                    "evidence": {"column": c, "auc": a}, "fact_refs": ["meta.roles.leakage"]})
    fat = f.get("fatigue")
    if fat and fat.get("drop_after"):
        k = fat["drop_after"]
        r1 = fat["overall"][0]["rate"]
        rk = next(p["rate"] for p in fat["overall"] if p["k"] == k + 1)
        out.append({"id": "fatigue", "severity": "medium", "kind": "plan",
                    "title": f"Conversion falls sharply after {k} contact{'s' if k > 1 else ''}",
                    "why": f"{r1:.1%} convert on the first contact but {rk:.1%} at contact {k + 1}.",
                    "evidence": {"k": k + 1, "rate": rk, "first": r1}, "fact_refs": ["fatigue"]})
    for col, rows in f["segments"].items():
        for r in rows:
            if r["small"] or r["lift"] is None:
                continue
            lo, hi = r["ci"]
            if r["lift"] >= 1.5 and lo > overall:
                out.append({"id": f"segment_high:{r['id']}", "severity": "info", "kind": "opportunity",
                            "title": f"{col} = {r['value']} converts {r['lift']:.1f}× the average",
                            "why": f"{r['rate']:.1%} vs {overall:.1%} overall, {r['n']:,} customers.",
                            "evidence": {"rate": r["rate"], "n": r["n"]}, "fact_refs": [f"segments.{col}.{r['id']}"]})
            elif r["lift"] <= 0.6 and hi < overall:
                out.append({"id": f"segment_low:{r['id']}", "severity": "medium", "kind": "risk",
                            "title": f"{col} = {r['value']} converts well below average",
                            "why": f"{r['rate']:.1%} vs {overall:.1%} overall, {r['n']:,} customers.",
                            "evidence": {"rate": r["rate"], "n": r["n"]}, "fact_refs": [f"segments.{col}.{r['id']}"]})
    tr = f.get("trend", {}).get("points", [])
    if len(tr) >= 2 and tr[-1]["n"] >= MIN_SEGMENT and tr[-1]["rate"] < tr[-2]["ci"][0]:
        out.append({"id": "trend_drop", "severity": "medium", "kind": "risk",
                    "title": f"Conversion dropped in {tr[-1]['period']}",
                    "why": f"{tr[-1]['rate']:.1%} vs {tr[-2]['rate']:.1%} in {tr[-2]['period']}.",
                    "evidence": {"last": tr[-1], "previous": tr[-2]}, "fact_refs": ["trend"]})
    for c, s in f["quality"]["sentinels"].items():
        if s["share"] > 0.5:
            out.append({"id": f"sentinel:{c}", "severity": "info", "kind": "data",
                        "title": f"`{c}` = {s['value']} means 'never contacted before' for {s['share']:.0%} of rows",
                        "why": "Treat it as a category, not a number.", "evidence": s, "fact_refs": ["quality.sentinels"]})
    for c, share in f["quality"]["unknown_levels"].items():
        if share > 0.3:
            out.append({"id": f"unknown_share:{c}", "severity": "info", "kind": "data",
                        "title": f"`{c}` is 'unknown' for {share:.0%} of rows",
                        "why": "Results for this column describe a minority of customers.",
                        "evidence": {"share": share}, "fact_refs": ["quality.unknown_levels"]})
    if overall < 0.05:
        out.append({"id": "imbalance", "severity": "info", "kind": "data",
                    "title": f"Only {overall:.1%} of customers convert",
                    "why": "Rare outcomes make segment rates noisy; check the ranges.", "evidence": {"rate": overall},
                    "fact_refs": ["kpis.conversion_rate"]})
    order = {"high": 0, "medium": 1, "info": 2}
    out.sort(key=lambda a: order[a["severity"]])
    return out


# ---------------------------------------------------------------- campaign performance

def _ratio(a, b):
    return float(a) / float(b) if a is not None and b else None


def _campaign_metrics(g: pd.DataFrame, r: dict) -> dict:
    s = {k: float(g[r[k]].sum()) for k in ("spend", "impressions", "viewable_impressions", "invalid_impressions",
                                           "clicks", "conversions", "revenue") if r.get(k)}
    return {**s, "ctr": _ratio(s.get("clicks"), s.get("impressions")),
            "cpm": _ratio(s.get("spend", 0) * 1000, s.get("impressions")),
            "cpc": _ratio(s.get("spend"), s.get("clicks")), "cpa": _ratio(s.get("spend"), s.get("conversions")),
            "roas": _ratio(s.get("revenue"), s.get("spend")),
            "viewability": _ratio(s.get("viewable_impressions"), s.get("impressions")),
            "invalid_share": _ratio(s.get("invalid_impressions"), s.get("impressions"))}


def _campaign_facts(df: pd.DataFrame, roles: dict, meta: dict) -> dict:
    m = _campaign_metrics(df, roles)
    labels = [("spend", "Spend", "money", "sum of {spend}"), ("conversions", "Conversions", "int", "sum of {conversions}"),
              ("cpa", "Cost per acquisition", "money", "spend ÷ conversions (IAB: CPA)"),
              ("roas", "Return on ad spend", "x", "revenue ÷ spend"), ("ctr", "Click-through rate", "pct", "clicks ÷ impressions (IAB: CTR)"),
              ("viewability", "Viewability rate", "pct", "viewable ÷ measured impressions (MRC)")]
    kpis = []
    for key, label, fmt, src in labels:
        if m.get(key) is not None:
            kpis.append({"id": key, "label": label, "value": m[key], "format": fmt, "source": src.format(**{k: roles.get(k, k) for k in ("spend", "conversions")})})
    f: dict = {"kpis": kpis, "segments": {}, "alerts": []}
    for col in roles.get("segment_candidates", []):
        rows = [{"id": f"{col}={v}", "value": str(v), **_campaign_metrics(g, roles)} for v, g in df.groupby(col)]
        rows.sort(key=lambda r: -(r.get("roas") or 0))
        f["segments"][col] = rows
    dc = roles.get("date")
    if dc:
        d = pd.to_datetime(df[dc], errors="coerce")
        if d.notna().mean() > 0.9:
            meta["period"] = {"from": str(d.min().date()), "to": str(d.max().date()), "has_year": True,
                              "label": f"{d.min():%d %b %Y} – {d.max():%d %b %Y}"}
            per = d.dt.to_period("W").astype(str) if (d.max() - d.min()).days < 200 else d.dt.to_period("M").astype(str)
            f["trend"] = {"by": "period", "points": [{"period": p, **_campaign_metrics(g, roles)} for p, g in df.groupby(per)]}
    meta.setdefault("period", {"label": f"{len(df):,} rows", "has_year": False})
    pts = f.get("trend", {}).get("points", [])
    if len(pts) >= 4 and pts[-1].get("cpa") and pts[-2].get("cpa"):
        prev = [p["cpa"] for p in pts[-5:-1] if p.get("cpa")]
        avg = sum(prev) / len(prev)
        if pts[-1]["cpa"] > 1.3 * avg:
            f["alerts"].append({"id": "cpa_jump", "severity": "medium", "kind": "risk",
                                "title": f"Cost per acquisition jumped in {pts[-1]['period']}",
                                "why": f"{pts[-1]['cpa']:,.2f} vs an average of {avg:,.2f} over the previous periods.",
                                "evidence": {"last": pts[-1]["cpa"], "avg": avg}, "fact_refs": ["trend"]})
    if (m.get("invalid_share") or 0) > 0.05:
        f["alerts"].append({"id": "invalid_traffic", "severity": "medium", "kind": "data",
                            "title": f"{m['invalid_share']:.1%} of impressions are invalid traffic",
                            "why": "IAB/MRC guidance is to filter invalid traffic before reporting.",
                            "evidence": {"share": m["invalid_share"]}, "fact_refs": ["kpis"]})
    for col, rows in f["segments"].items():
        good = [r for r in rows if r.get("roas") is not None]
        if len(good) >= 2 and good[-1]["roas"] < 1:
            r = good[-1]
            f["alerts"].append({"id": f"segment_low:{r['id']}", "severity": "medium", "kind": "risk",
                                "title": f"{col} = {r['value']} returns less than it costs",
                                "why": f"ROAS {r['roas']:.2f} (revenue ÷ spend).", "evidence": {"roas": r["roas"]},
                                "fact_refs": [f"segments.{col}.{r['id']}"]})
    return f


# ---------------------------------------------------------------- entry points

# ---------------------------------------------------------------- date range

def _as_dates(s: pd.Series) -> pd.Series:
    return s if pd.api.types.is_datetime64_any_dtype(s) else pd.to_datetime(s, errors="coerce", format="mixed")


def date_bounds(df: pd.DataFrame, roles: dict) -> dict | None:
    """What the date-range picker can offer: full dates (from/to) or month names only."""
    col = roles.get("date")
    if not col or col not in df.columns:
        return None
    low = df[col].astype(str).str.lower().str[:3]
    if not pd.api.types.is_datetime64_any_dtype(df[col]) and low.isin(MONTHS).mean() > 0.9:
        months = [m for m in MONTHS if m in set(low)]
        return {"column": col, "kind": "month", "options": months, "min": months[0], "max": months[-1]} if len(months) > 1 else None
    d = _as_dates(df[col])
    if d.notna().mean() < 0.5 or d.min() == d.max():   # rows without a date drop out when a range is set
        return None
    return {"column": col, "kind": "date", "min": str(d.min().date()), "max": str(d.max().date())}


def apply_range(df: pd.DataFrame, roles: dict, rng: dict | None) -> pd.DataFrame:
    """Keep rows inside {"from", "to"} (inclusive). Months are compared in calendar order."""
    b = date_bounds(df, roles)
    if not rng or not b or not (rng.get("from") or rng.get("to")):
        return df
    col = b["column"]
    if b["kind"] == "month":
        pos = df[col].astype(str).str.lower().str[:3].map({m: i for i, m in enumerate(MONTHS)})
        ok = lambda v, dflt: v if v in MONTHS else dflt   # noqa: E731 - a date from another file: ignore it
        lo = MONTHS.index(ok(rng.get("from"), b["min"]))
        hi = MONTHS.index(ok(rng.get("to"), b["max"]))
        return df[pos.between(min(lo, hi), max(lo, hi))]
    d = _as_dates(df[col])
    keep = pd.Series(True, index=df.index)
    for key, cmp in (("from", lambda t: d >= t), ("to", lambda t: d < t + pd.Timedelta(days=1))):
        try:
            if rng.get(key):
                keep &= cmp(pd.Timestamp(rng[key]))
        except ValueError:   # a month name from another file: ignore it
            pass
    return df[keep]


def build_facts(df: pd.DataFrame, name: str, roles: dict | None = None) -> dict:
    t0 = time.perf_counter()
    profile = profile_dataframe(df, name)
    roles = roles or detect_roles(df, profile)
    try:
        h = hashlib.sha256(pd.util.hash_pandas_object(df, index=False).values.tobytes()).hexdigest()[:16]
    except TypeError:   # list/dict cells from nested JSON
        h = hashlib.sha256(pd.util.hash_pandas_object(df.astype(str), index=False).values.tobytes()).hexdigest()[:16]
    meta = {"dataset": name, "rows": int(len(df)), "cols": int(df.shape[1]), "hash": h, "kind": roles["kind"], "roles": roles}
    if roles["kind"] == "campaign_performance":
        body = _campaign_facts(df, roles, meta)
    elif roles.get("outcome"):
        body = _customer_facts(df, roles, meta)
    elif (mc := _metric_column(df, roles)):
        body = _metric_facts(df, roles, meta, mc)
    else:
        meta["period"] = {"label": f"{len(df):,} rows", "has_year": False}
        body = {"kpis": [{"id": "rows", "label": "Rows", "value": int(len(df)), "format": "int", "source": "row count"}],
                "segments": {}, "alerts": [{"id": "no_outcome", "severity": "info", "kind": "data",
                                            "title": "No yes/no outcome column found",
                                            "why": "Add a file with a yes/no result (bought, converted, churned) to unlock rates and the planner.",
                                            "evidence": {}, "fact_refs": []}]}
    if roles["kind"] != "campaign_performance":
        v = value_breakdown(df, roles)
        if v:
            body["value"] = v
            out = roles.get("outcome")
            if out and v["column"] in body.get("segments", {}):   # only buyers have an amount: splitting the rate by it is circular
                neg = df[out["column"]].astype(str) != str(out["positive"])
                if neg.any() and (pd.to_numeric(df.loc[neg, v["column"]], errors="coerce").fillna(0) == 0).mean() > 0.95:
                    body["segments"].pop(v["column"])
                    ref = f"segments.{v['column']}."
                    body["alerts"] = [a for a in body.get("alerts", []) if not any(str(r).startswith(ref) for r in a.get("fact_refs", []))]
    meta["built_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    meta["build_ms"] = int((time.perf_counter() - t0) * 1000)
    return _clean({"version": VERSION, "meta": meta, **body})


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return _num(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def lookup(facts: dict, ref: str):
    """Resolve a citation like 'kpis.conversion_rate' or 'segments.job.job=student'."""
    parts = ref.split(".", 2)
    if parts[0] == "kpis" and len(parts) > 1:
        return next((k for k in facts.get("kpis", []) if k["id"] == ref[5:]), None)
    if parts[0] == "segments":   # column names may contain dots (emp.var.rate): match known columns
        for col, rows in facts.get("segments", {}).items():
            if ref.startswith(f"segments.{col}."):
                rid = ref[len(f"segments.{col}."):]
                hit = next((r for r in rows if r["id"] == rid), None)
                if hit:
                    return hit
        return None
    if parts[0] == "alerts" and len(parts) > 1:
        return next((a for a in facts.get("alerts", []) if a["id"] == ".".join(parts[1:])), None)
    cur = facts
    for p in ref.split("."):
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


# ---------------------------------------------------------------- contact planner

def plan(facts: dict, params: dict) -> dict:
    """Split a pool of contacts across segments. Pure function of the facts and slider values."""
    if facts["meta"]["kind"] != "customer_outcome" or not facts.get("segments"):
        raise ValueError("The contact planner needs customer-level data with a yes/no outcome.")
    split_by = params.get("split_by") or next(iter(facts["segments"]))
    rows = facts["segments"].get(split_by)
    if rows is None:
        raise ValueError(f"Unknown segment column: {split_by}")
    pool = max(0, int(params.get("pool", 10000)))
    reserve_pct = min(0.9, max(0.0, float(params.get("reserve_pct", 0.10))))
    alpha = min(1.0, max(0.0, float(params.get("alpha", 0.7))))
    max_per = max(1, int(params.get("max_per_customer", 3)))
    include = set(params["include"] if params.get("include") is not None else [r["id"] for r in rows])
    reserve = int(round(pool * reserve_pct))
    to_alloc = pool - reserve
    curve = {p["k"]: p["rate"] for p in (facts.get("fatigue") or {}).get("overall", [])}
    first = curve.get(1)

    def expected(r, contacts):
        """Customers reached once, then again up to max_per, each attempt at the fatigue-scaled rate."""
        if contacts <= 0:
            return 0.0, 0.0, 0.0
        tot = lo = hi = 0.0
        left, k = contacts, 1
        while left > 0 and k <= max_per:
            reach = min(left, r["n"])
            scale = (curve.get(k, curve.get(max(curve) if curve else 1, first)) / first) if first else 1.0
            tot += reach * r["rate"] * scale
            lo += reach * r["ci"][0] * scale
            hi += reach * r["ci"][1] * scale
            left -= reach
            k += 1
        return tot, lo, hi

    def allocate(a):
        sel = [r for r in rows if r["id"] in include]
        if not sel:
            return {}
        rsum = sum(r["rate"] for r in sel) or 1
        w = {r["id"]: a * r["rate"] / rsum + (1 - a) / len(sel) for r in sel}
        cap = {r["id"]: r["n"] * max_per for r in sel}
        alloc = {i: 0 for i in w}
        left = to_alloc
        active = set(w)
        while left > 0 and active:
            ws = sum(w[i] for i in active)
            step = {i: left * w[i] / ws for i in active}
            given = 0
            for i in list(active):
                add = min(int(step[i]), cap[i] - alloc[i])
                alloc[i] += add
                given += add
                if alloc[i] >= cap[i]:
                    active.discard(i)
            left -= given
            if given == 0:   # rounding remainder: hand out one by one to the best remaining segments
                for i in sorted(active, key=lambda i: -w[i]):
                    if left <= 0:
                        break
                    alloc[i] += 1
                    left -= 1
                    if alloc[i] >= cap[i]:
                        active.discard(i)
        return alloc

    def totals(alloc):
        t = [0.0, 0.0, 0.0]
        for r in rows:
            e = expected(r, alloc.get(r["id"], 0))
            t = [a + b for a, b in zip(t, e)]
        return t

    alloc = allocate(alpha)
    even = allocate(0.0)
    out_rows = []
    for r in rows:
        c = alloc.get(r["id"], 0)
        e, lo, hi = expected(r, c)
        out_rows.append({"id": r["id"], "value": r["value"], "included": r["id"] in include, "n": r["n"],
                         "rate": r["rate"], "small": r["small"], "contacts": c, "expected": e, "expected_ci": [lo, hi]})
    tot, even_tot = totals(alloc), totals(even)
    allocated = sum(alloc.values())
    return {"split_by": split_by, "pool": pool, "reserve": reserve, "to_allocate": to_alloc, "allocated": allocated,
            "unallocated": to_alloc - allocated, "alpha": alpha, "max_per_customer": max_per,
            "expected": tot[0], "expected_ci": [tot[1], tot[2]], "even_expected": even_tot[0],
            "vs_even": (tot[0] / even_tot[0] - 1) if even_tot[0] else None,
            "rows": sorted(out_rows, key=lambda r: -r["contacts"]),
            "note": "Estimate from past data: correlation, not proven uplift. A draft; it makes no calls."}
