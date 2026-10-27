"""Dataset profiling: a compact, JSON-safe summary used by the UI and the LLM prompt."""
from __future__ import annotations

import re

import math

import pandas as pd

# Names that almost always mean "the thing to predict". Exact matches win over substrings, and
# strong names win over weak ones, so `y` beats `default` (a feature in bank data) and
# `poutcome` (the previous campaign's outcome) never beats the real target.
STRONG_TARGET_HINTS = ("target", "label", "y", "class", "churn", "survived", "fraud", "diagnosis",
                       "species", "outcome")
WEAK_TARGET_HINTS = ("saleprice", "price", "sales", "revenue", "income", "salary", "default",
                     "rating", "score")
TARGET_HINTS = STRONG_TARGET_HINTS + WEAK_TARGET_HINTS


def _num(x) -> float | None:
    try:
        f = float(x)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return float(f"{f:.6g}")


def column_kind(s: pd.Series) -> str:
    if pd.api.types.is_bool_dtype(s):
        return "boolean"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "datetime"
    nonnull = s.dropna()
    if nonnull.empty:
        return "empty"
    n_unique = nonnull.nunique()
    if pd.api.types.is_numeric_dtype(s):
        name = str(s.name).lower()
        if (
            pd.api.types.is_integer_dtype(s)
            and n_unique == len(nonnull)
            and len(nonnull) > 20
            and (name in ("id", "index") or name.endswith("id") or name.endswith("_id"))
        ):
            return "id"
        return "numeric"
    avg_len = nonnull.astype(str).str.len().mean()
    if n_unique == len(nonnull) and len(nonnull) > 20 and avg_len < 40:
        return "id"
    if avg_len > 40 and n_unique / len(nonnull) > 0.5:
        return "text"
    return "categorical"


def _column_profile(s: pd.Series, n_rows: int) -> dict:
    kind = column_kind(s)
    nonnull = s.dropna()
    info: dict = {
        "name": str(s.name),
        "dtype": str(s.dtype),
        "kind": kind,
        "missing": int(s.isna().sum()),
        "missing_pct": round(100 * s.isna().sum() / max(n_rows, 1), 2),
        "unique": int(nonnull.nunique()),
        "examples": [str(v)[:40] for v in nonnull.unique()[:3]],
    }
    if kind == "numeric" and not nonnull.empty:
        d = nonnull.describe()
        info["stats"] = {
            "min": _num(d["min"]), "q1": _num(d["25%"]), "median": _num(d["50%"]),
            "mean": _num(d["mean"]), "q3": _num(d["75%"]), "max": _num(d["max"]),
            "std": _num(d["std"]), "skew": _num(nonnull.skew()),
        }
    elif kind in ("categorical", "boolean"):
        vc = nonnull.astype(str).value_counts().head(5)
        info["top"] = [[str(k)[:40], int(v)] for k, v in vc.items()]
    elif kind == "datetime" and not nonnull.empty:
        info["stats"] = {"min": nonnull.min().isoformat(), "max": nonnull.max().isoformat()}
    return info


def profile_dataframe(df: pd.DataFrame, name: str) -> dict:
    n_rows = len(df)
    columns = [_column_profile(df[c], n_rows) for c in df.columns]
    with pd.option_context("display.width", 200):
        head_text = df.head(3).to_string(max_cols=20, max_colwidth=24)
    return {
        "name": name,
        "rows": n_rows,
        "cols": df.shape[1],
        "memory_mb": round(df.memory_usage(deep=True).sum() / 1e6, 2),
        "duplicates": int(df.duplicated().sum()) if n_rows <= 500_000 else None,
        "missing_cells": int(df.isna().sum().sum()),
        "columns": columns,
        "head_text": head_text,
    }


def profile_to_text(p: dict, max_cols: int = 60, head_rows: int = 1000) -> str:
    """Render a profile as compact text for the LLM system prompt."""
    lines = [
        f"### Dataset `{p['name']}`  (Python variable `{p['name']}`; "
        f"file: {p.get('filename', '?')})",
        f"{p['rows']:,} rows x {p['cols']} columns; {p['missing_cells']:,} missing cells; "
        f"duplicate rows: {p['duplicates']}",
        "Columns:",
    ]
    if p.get("cleaning"):
        lines.insert(2, p["cleaning"] + " (done automatically at upload; mention it when it matters).")
    for c in p["columns"][:max_cols]:
        bits = [f"- `{c['name']}` [{c['kind']}, {c['dtype']}]"]
        if c["missing"]:
            bits.append(f"missing={c['missing_pct']}%")
        bits.append(f"unique={c['unique']}")
        if c["kind"] == "numeric" and "stats" in c:
            s = c["stats"]
            bits.append(
                f"min={s['min']} median={s['median']} mean={s['mean']} max={s['max']}"
            )
        elif c["kind"] in ("categorical", "boolean") and c.get("top"):
            bits.append("top: " + ", ".join(f"{k} ({v})" for k, v in c["top"][:4]))
        elif c["kind"] == "datetime" and "stats" in c:
            bits.append(f"range {c['stats']['min'][:10]} .. {c['stats']['max'][:10]}")
        lines.append(" ".join(bits))
    if len(p["columns"]) > max_cols:
        lines.append(f"... and {len(p['columns']) - max_cols} more columns (inspect with df.info())")
    head = "\n".join(p["head_text"].splitlines()[: 1 + head_rows])  # header + N rows
    lines.append("First rows:\n" + head)
    return "\n".join(lines)


def guess_target(p: dict) -> str | None:
    """Pick the most plausible prediction target, or None."""
    usable = [
        c for c in p["columns"]
        if c["kind"] in ("numeric", "boolean", "categorical")
        and (c["kind"] != "categorical" or 2 <= c["unique"] <= 20)
        and c["unique"] >= 2
    ]
    if not usable:
        return None
    for hints in (STRONG_TARGET_HINTS, WEAK_TARGET_HINTS):
        for exact in (True, False):           # a column called exactly "y" beats one merely containing "outcome"
            for hint in hints:
                for c in usable:
                    lname = c["name"].lower()
                    if lname == hint or (not exact and len(hint) > 2 and hint in lname):
                        return c["name"]
    return usable[-1]["name"]


def task_type(p: dict, target: str) -> str:
    col = next(c for c in p["columns"] if c["name"] == target)
    if col["kind"] in ("boolean", "categorical"):
        return "classification"
    if col["kind"] == "numeric" and col["unique"] <= 8:
        return "classification"
    return "regression"


def suggest_questions(p: dict) -> list[str]:
    names = " ".join(c["name"].lower() for c in p["columns"])
    if re.search(r"impress", names) and re.search(r"click|conver|spend|cost", names):  # ad performance data
        return [   # the marketer's six questions: working, funnel, efficiency, targeting, next steps, trust
            "What's working: which channel, campaign type and audience give the best ROI, and is the gap bigger than noise?",
            "Where do we lose people? Show the funnel by channel, each stage as a share of impressions.",
            "Which channels have the lowest cost per lead and per conversion, and are the cheapest also the best quality?",
            "Which audiences convert best on each channel, and where are we spending heavily for little return?",
            "Where should I move budget to raise ROI, and how sure can we be?",
            "Can I trust this data? Check impossible rows, small groups and whether there is a real time trend.",
        ]
    numeric = [c["name"] for c in p["columns"] if c["kind"] == "numeric"]
    dates = [c["name"] for c in p["columns"] if c["kind"] == "datetime"]
    out = ["Give me an overview of this dataset and flag any data quality issues."]
    if numeric:
        out.append("Show the distributions of the key numeric columns.")
    if len(numeric) >= 2:
        out.append("Which variables are most strongly correlated? Show a heatmap.")
    if dates and numeric:
        out.append(f"Plot {numeric[0]} over time ({dates[0]}) and describe the trend.")
    target = guess_target(p)
    if target:
        out.append(f"Predict {target} from the other columns and show which features matter most.")
    return out[:4]
