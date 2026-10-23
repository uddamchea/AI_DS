"""Missing cells at upload: fill them when a sensible value exists, remove rows when the result is
unknown, and leave alone what must not be invented (IDs, dates, mostly-empty columns). Every
change is recorded so the Command center can list it under "What needs attention".
"""
from __future__ import annotations

import pandas as pd

MOSTLY_EMPTY = 0.6      # columns missing more than this share are left as they are
FEW_MISSING = 0.05      # categories missing less than this share get the most common value


def _is_id(name: str, s: pd.Series) -> bool:
    """IDs: a name like id/key/code, or whole-number/text values that never repeat. Unique decimals are measurements."""
    import re
    x = s.dropna()
    if re.search(r"(^|_)(id|key|code|uuid|number)$|^id_", str(name), re.I):
        return True
    if pd.api.types.is_float_dtype(x) and not (x == x.round()).all():
        return False
    return len(x) > 50 and x.nunique() == len(x)


def fill_missing(df: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    """Return the cleaned table and a list of changes: {column, action, cells, value, reason}."""
    from .facts import _metric_column, detect_roles   # local import: facts imports heavy modules

    if not df.isna().any().any():
        return df, []
    df = df.copy()
    changes: list[dict] = []
    try:
        roles = detect_roles(df)
    except Exception:  # noqa: BLE001 - cleaning must never block an upload
        roles = {}
    results = [c for c in [(roles.get("outcome") or {}).get("column"),
                           _metric_column(df, roles) if not roles.get("outcome") and roles.get("kind") != "campaign_performance" else None] if c]

    # 1. the result itself is unknown: the row cannot count, so it is removed
    for c in results:
        n = int(df[c].isna().sum())
        if n and n < len(df) * 0.5:
            df = df[df[c].notna()].reset_index(drop=True)
            changes.append({"column": c, "action": "removed rows", "cells": n,
                            "reason": "the main result is blank, so these rows cannot be counted"})

    for c in df.columns:
        s = df[c]
        n = int(s.isna().sum())
        if not n:
            continue
        share = n / len(df)
        if c in results:
            continue
        if pd.api.types.is_datetime64_any_dtype(s):
            changes.append({"column": c, "action": "left blank", "cells": n,
                            "reason": "dates cannot be guessed; these rows are left out of time trends only"})
            continue
        if _is_id(c, s):
            changes.append({"column": c, "action": "left blank", "cells": n, "reason": "IDs cannot be guessed"})
            continue
        if share > MOSTLY_EMPTY:
            changes.append({"column": c, "action": "left blank", "cells": n,
                            "reason": f"{share:.0%} empty, too little to fill reliably; not used for groups or models"})
            continue
        if pd.api.types.is_bool_dtype(s) or s.dropna().nunique() == 2:
            v = s.mode().iat[0]
            df[c] = s.fillna(v)
            changes.append({"column": c, "action": "filled", "cells": n, "value": str(v), "reason": "most common of two values"})
        elif pd.api.types.is_numeric_dtype(s):
            x = s.dropna()
            whole = bool((x == x.round()).all())
            skewed = abs(float(x.skew())) > 1 if len(x) > 2 else True
            v = float(x.median() if skewed or whole else x.mean())
            if whole:
                v = round(v)
            df[c] = s.fillna(v)
            how = "median" if skewed or whole else "average"
            shown = f"{v:,.0f}" if whole or abs(v) >= 100 else f"{v:,.3g}"
            changes.append({"column": c, "action": "filled", "cells": n, "value": shown,
                            "reason": f"{how} ({'skewed numbers' if skewed else 'whole numbers' if whole else 'evenly spread numbers'})"})
        elif s.dropna().nunique() <= 50:
            if share <= FEW_MISSING:
                v = s.mode().iat[0]
                df[c] = s.fillna(v)
                changes.append({"column": c, "action": "filled", "cells": n, "value": str(v), "reason": "most common category (few blanks)"})
            else:
                df[c] = s.fillna("Unknown")
                changes.append({"column": c, "action": "filled", "cells": n, "value": "Unknown",
                                "reason": "too many blanks to guess one category; kept as its own group"})
        else:
            changes.append({"column": c, "action": "left blank", "cells": n, "reason": "free text cannot be guessed"})
    return df, changes


def summary(changes: list[dict]) -> str:
    filled = sum(c["cells"] for c in changes if c["action"] == "filled")
    cols = len([c for c in changes if c["action"] == "filled"])
    removed = sum(c["cells"] for c in changes if c["action"] == "removed rows")
    parts = []
    if filled:
        parts.append(f"filled {filled:,} missing cells in {cols} column{'s' if cols != 1 else ''}")
    if removed:
        parts.append(f"removed {removed:,} rows with no result")
    blank = [c["column"] for c in changes if c["action"] == "left blank"]
    if blank:
        parts.append(f"left {', '.join(blank[:4])}{'…' if len(blank) > 4 else ''} blank")
    return ("Missing data: " + "; ".join(parts)) if parts else ""


def detail(c: dict) -> str:
    if c["action"] == "filled":
        return f"{c['column']}: {c['cells']:,} blanks filled with {c['value']} ({c['reason']})"
    if c["action"] == "removed rows":
        return f"{c['column']}: {c['cells']:,} rows removed ({c['reason']})"
    return f"{c['column']}: {c['cells']:,} blanks left ({c['reason']})"
