"""Connections between loaded datasets: shared keys, shared dimensions, overlapping periods, and
insights that only appear when the files are combined. Pure pandas, no AI calls.

find_links(frames, facts) -> {"datasets": [...], "links": [...], "insights": [...]}
"""
from __future__ import annotations

import re
from itertools import combinations

import pandas as pd

from .facts import MIN_SEGMENT, _segment_series, wilson

MAX_VALUES = 200_000     # unique values compared per column
MIN_KEY_MATCH = 0.3      # share of one side's keys found in the other side


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _values(s: pd.Series) -> set:
    u = s.dropna().astype(str).str.strip().str.lower().unique()
    return set(u[:MAX_VALUES])


def _keyish(s: pd.Series) -> bool:
    n = s.notna().sum()
    return n > 0 and s.nunique() / n > 0.9


def _period(f: dict) -> tuple[str, str] | None:
    p = (f or {}).get("meta", {}).get("period", {})
    return (p["from"], p["to"]) if p.get("has_year") and p.get("from") else None


def _cached(cache: dict, df: pd.DataFrame, col: str) -> tuple[set, bool]:
    """Each column's value set and key-likeness, computed once per call (columns are compared many times)."""
    k = (id(df), col)
    if k not in cache:
        cache[k] = (_values(df[col]), _keyish(df[col]))
    return cache[k]


def _pair_links(a: str, da: pd.DataFrame, b: str, db: pd.DataFrame, fa: dict, fb: dict, cache: dict | None = None) -> list[dict]:
    cache = {} if cache is None else cache
    out = []
    skip = lambda s: pd.api.types.is_float_dtype(s) or pd.api.types.is_bool_dtype(s)   # noqa: E731 - never IDs or categories
    for ca in da.columns:
        if skip(da[ca]):
            continue
        for cb in db.columns:
            if skip(db[cb]):
                continue
            same_name = _norm(ca) == _norm(cb)
            both_text = not pd.api.types.is_numeric_dtype(da[ca]) and not pd.api.types.is_numeric_dtype(db[cb])
            if not (same_name or both_text):
                continue
            (va, ka), (vb, kb) = _cached(cache, da, ca), _cached(cache, db, cb)
            if not va or not vb:
                continue
            common = va & vb
            if not common:
                continue
            lookup = same_name and len(common) >= 2 and (len(va) <= 50 or len(vb) <= 50)   # small lookup table, e.g. channels
            if (ka or kb) and (len(common) >= 20 or lookup):
                share_a, share_b = len(common) / len(va), len(common) / len(vb)
                if max(share_a, share_b) < MIN_KEY_MATCH:
                    continue
                kind = "one-to-one" if ka and kb else "one-to-many" if ka else "many-to-one"
                out.append({"type": "key", "left": a, "left_col": ca, "right": b, "right_col": cb, "relation": kind,
                            "matched": len(common), "left_share": share_a, "right_share": share_b,
                            "text": f"{a}.{ca} matches {b}.{cb}: {len(common):,} shared values "
                                    f"({share_a:.0%} of {a}, {share_b:.0%} of {b}), {kind}."})
            elif 2 <= len(va) <= 50 and 2 <= len(vb) <= 50 and len(common) >= 2 and len(common) / min(len(va), len(vb)) >= 0.5:
                out.append({"type": "dimension", "left": a, "left_col": ca, "right": b, "right_col": cb,
                            "values": sorted(common)[:20],
                            "text": f"{a}.{ca} and {b}.{cb} share {len(common)} categories: " + ", ".join(sorted(common)[:6])
                                    + ("…" if len(common) > 6 else "") + "."})
    pa, pb = _period(fa), _period(fb)
    if pa and pb:
        lo, hi = max(pa[0], pb[0]), min(pa[1], pb[1])
        out.append({"type": "period", "left": a, "right": b, "overlap": lo <= hi, "from": lo, "to": hi,
                    "text": (f"Both cover {lo} to {hi}." if lo <= hi else
                             f"No overlap in time: {a} is {pa[0]}–{pa[1]}, {b} is {pb[0]}–{pb[1]}.")})
    return out


def _outcome(f: dict):
    o = (f or {}).get("meta", {}).get("roles", {}).get("outcome")
    return (o["column"], str(o["positive"])) if o else None


def _join_insights(link: dict, frames: dict, facts: dict) -> list[dict]:
    """For a key link where one side has a yes/no outcome: outcome rate by the other side's columns."""
    out = []
    for side, other in (("left", "right"), ("right", "left")):
        name, oname = link[side], link[other]
        oc = _outcome(facts.get(name))
        if not oc:
            continue
        base = frames[name]
        extra = frames[oname].drop_duplicates(link[f"{other}_col"])
        key_b, key_e = link[f"{side}_col"], link[f"{other}_col"]
        left = base.assign(_k=base[key_b].astype(str).str.strip().str.lower())
        right = extra.assign(_k=extra[key_e].astype(str).str.strip().str.lower())
        cols = [c for c in right.columns if c not in ("_k", key_e) and c not in left.columns]
        m = left.merge(right[["_k", *cols]], on="_k", how="inner")
        if len(m) < MIN_SEGMENT:
            continue
        y = (m[oc[0]].astype(str) == oc[1]).astype(int)
        overall = float(y.mean())
        word = "churn" if re.search(r"churn|cancel|lapse|attrit", oc[0], re.I) else "conversion"
        for c in cols:
            if pd.api.types.is_datetime64_any_dtype(m[c]) or (m[c].nunique() > 30 and not pd.api.types.is_numeric_dtype(m[c])):
                continue
            seg = _segment_series(m, c)
            rows = []
            for v, g in y.groupby(seg, observed=True):
                if len(g) < 50:
                    continue
                k, n = int(g.sum()), int(len(g))
                ci = wilson(k, n)
                rows.append({"value": str(v), "n": n, "rate": k / n, "ci": ci, "lift": (k / n) / overall if overall else None})
            if len(rows) < 2:
                continue
            rows.sort(key=lambda r: -r["rate"])
            hi, lo = rows[0], rows[-1]
            separated = hi["ci"][0] > lo["ci"][1]
            out.append({"id": f"join:{name}:{oname}:{c}", "datasets": [name, oname], "column": f"{oname}.{c}",
                        "outcome": f"{name}.{oc[0]}", "matched_rows": int(len(m)), "overall": overall, "rows": rows,
                        "strength": (hi["rate"] - lo["rate"]) if separated else 0.0,
                        "title": f"{word.title()} by {c} (from {oname})",
                        "text": (f"Joining {name} with {oname} on {key_b} ({len(m):,} matched customers): {word} is "
                                 f"{hi['rate']:.1%} for {c} = {hi['value']} vs {lo['rate']:.1%} for {lo['value']}"
                                 + ("." if separated else " (ranges overlap; may be noise)."))})
    return out


def _dimension_insight(link: dict, facts: dict) -> dict | None:
    """Side-by-side view of a shared category: each file's own headline metric per value."""
    rows = []
    for side in ("left", "right"):
        f = facts.get(link[side]) or {}
        if (f.get("meta") or {}).get("metric"):   # group averages, not rates: not comparable across files
            return None
        seg = f.get("segments", {}).get(link[f"{side}_col"])
        if not seg:
            return None
        rows.append({str(r["value"]).lower(): r for r in seg})
    common = [v for v in link["values"] if v in rows[0] and v in rows[1]]
    if len(common) < 2:
        return None

    def metric(r):
        if r.get("rate") is not None:
            return ("rate", r["rate"])
        if r.get("roas") is not None:
            return ("roas", r["roas"])
        return ("cpa", r.get("cpa"))

    table = [{"value": v, link["left"]: dict([metric(rows[0][v])]), link["right"]: dict([metric(rows[1][v])])} for v in common]
    return {"id": f"dim:{link['left']}:{link['right']}:{link['left_col']}", "datasets": [link["left"], link["right"]],
            "column": link["left_col"], "rows": table, "strength": 0.0,
            "title": f"{link['left_col']} in both files",
            "text": f"{link['left']} and {link['right']} can be compared side by side by {link['left_col']} ({len(common)} shared values)."}


def find_links(frames: dict[str, pd.DataFrame], facts: dict[str, dict]) -> dict:
    links, insights, cache = [], [], {}
    for a, b in combinations(frames, 2):
        pl = _pair_links(a, frames[a], b, frames[b], facts.get(a), facts.get(b), cache)
        links += pl
        for l in pl:
            if l["type"] == "key":
                insights += _join_insights(l, frames, facts)
            elif l["type"] == "dimension":
                d = _dimension_insight(l, facts)
                if d:
                    insights.append(d)
    insights.sort(key=lambda i: -i["strength"])
    order = {"key": 0, "dimension": 1, "period": 2}
    links.sort(key=lambda l: order[l["type"]])
    return {"datasets": [{"name": n, "rows": int(len(df)), "cols": int(df.shape[1])} for n, df in frames.items()],
            "links": links, "insights": insights[:12]}


# ---------------------------------------------------------------- combined data model

def _key_links(frames: dict[str, pd.DataFrame]) -> list[dict]:
    out, cache = [], {}
    for a, b in combinations(frames, 2):
        out += [l for l in _pair_links(a, frames[a], b, frames[b], {}, {}, cache) if l["type"] == "key"]
    return out


def _pick_base(frames: dict[str, pd.DataFrame], keys: list[dict], roles: dict[str, dict]) -> str:
    linked = {l["left"] for l in keys} | {l["right"] for l in keys}
    order = {n: i for i, n in enumerate(sorted(frames))}   # name order: never depends on upload order

    def score(n):
        if roles.get(n, {}).get("kind") == "campaign_performance":   # daily spend/clicks: the fact table
            return (2, True, -order[n])
        has_outcome = bool(roles.get(n, {}).get("outcome"))
        entity = any((l["left"] == n and l["relation"] in ("one-to-one", "one-to-many")) or
                     (l["right"] == n and l["relation"] in ("one-to-one", "many-to-one")) for l in keys)
        return (has_outcome, entity, -order[n])
    return max(linked, key=score)


def _aggregate(child: pd.DataFrame, key: str, prefix: str) -> pd.DataFrame:
    """One row per key: count, numeric sum/mean, most common category, latest date."""
    g = child.groupby(child["_k"])
    parts = {f"{prefix}_count": g.size()}
    for c in child.columns:
        if c in ("_k", key):
            continue
        s = child[c]
        if pd.api.types.is_bool_dtype(s):
            parts[f"{prefix}_share_{c}"] = g[c].mean()
        elif pd.api.types.is_numeric_dtype(s):
            parts[f"{prefix}_total_{c}"] = g[c].sum()
            parts[f"{prefix}_avg_{c}"] = g[c].mean()
        elif pd.api.types.is_datetime64_any_dtype(s):
            parts[f"{prefix}_last_{c}"] = g[c].max()
        elif s.nunique() <= 30:
            parts[f"{prefix}_top_{c}"] = g[c].agg(lambda x: x.mode().iat[0] if len(x.mode()) else None)
    return pd.DataFrame(parts).reset_index()


_SALES_FILE = re.compile(r"deal|won|closed|order|purchase|sale|convert|subscri|sign_?up", re.I)   # files whose rows are wins
_SALES = re.compile(r"deal|won|closed|order|purchase|sale|revenue|convert|subscri|sign_?up|churn|respon", re.I)


def _funnel_score(frames: dict[str, pd.DataFrame], keys: list[dict], base: str, roles: dict[str, dict]) -> tuple:
    """How good `base` is as the main table: its own yes/no outcome, or a directly linked sales file
    (deals, orders, won...) that a real share of its rows appear in and that sits fully inside it."""
    if roles.get(base, {}).get("kind") == "campaign_performance":   # daily spend/clicks: the fact table
        return (3, 1.0)
    own = (roles.get(base) or {}).get("outcome")
    best = (2 if own and _SALES.search(own["column"]) else 1, 0.0) if own else (0, 0.0)
    for l in keys:
        for here, there in (("left", "right"), ("right", "left")):
            if l[here] != base or not _SALES_FILE.search(l[there]):
                continue
            b = frames[base][l[f"{here}_col"]].dropna().astype(str).str.strip().str.lower()
            o = frames[l[there]][l[f"{there}_col"]].dropna().astype(str).str.strip().str.lower()
            if not b.is_unique or o.empty or not o.is_unique:   # a wins file has one row per lead/customer
                continue
            share = b.isin(set(o)).mean()            # how many base rows "convert"
            inside = o.isin(set(b)).mean()           # how much of the sales file belongs to this table
            if 0.005 < share <= 0.9 and inside >= 0.5:   # almost everyone "converting" is a detail file, not a sale
                best = max(best, (2, float(inside)))
    return best


def _join(frames: dict[str, pd.DataFrame], keys: list[dict], base: str) -> tuple[pd.DataFrame, list[dict], set]:
    """Left-join every reachable file onto `base`."""
    combined = frames[base].copy()
    joined, steps, todo = {base}, [], True
    while todo:
        todo = False
        for l in keys:
            for here, there in (("left", "right"), ("right", "left")):
                if l[here] not in joined or l[there] in joined:
                    continue
                t, tkey, hkey = l[there], l[f"{there}_col"], l[f"{here}_col"]
                if hkey not in combined.columns:
                    continue
                other = frames[t].copy()
                other["_k"] = other[tkey].astype(str).str.strip().str.lower()
                combined["_k"] = combined[hkey].astype(str).str.strip().str.lower()
                unique = other["_k"].is_unique
                if not unique and not combined.loc[combined[hkey].notna(), "_k"].is_unique:   # many-to-many: would double count
                    combined = combined.drop(columns="_k")
                    continue
                if unique:
                    add = other.drop(columns=[tkey])
                    add = add.rename(columns={c: (f"{t}_{c}" if c in combined.columns else c) for c in add.columns if c != "_k"})
                    how = "columns"
                else:
                    add = _aggregate(other, tkey, t)
                    how = "summarised per " + hkey
                cols = [c for c in add.columns if c != "_k"]
                before = len(combined)
                combined = combined.merge(add, on="_k", how="left")
                assert len(combined) == before   # left join on unique keys never adds rows
                matched = combined["_k"].isin(set(other["_k"]))
                combined[f"in_{t}"] = matched.map({True: "yes", False: "no"})
                if not unique:
                    combined[f"{t}_count"] = combined[f"{t}_count"].fillna(0).astype(int)
                combined = combined.drop(columns="_k")
                steps.append({"table": t, "on": f"{hkey} = {t}.{tkey}",
                              "relation": "one row each" if unique else "many rows each", "how": how,
                              "matched": int(matched.sum()), "matched_share": float(matched.mean()),
                              "columns": cols + [f"in_{t}"]})
                joined.add(t)
                todo = True
    return combined, steps, joined


def build_model(frames: dict[str, pd.DataFrame], roles: dict[str, dict] | None = None) -> dict | None:
    """Join related files into one table around the main (outcome) table. None if nothing links.

    Upload order never matters: files are taken in name order and every linked file is tried as the
    main table; the one giving a real yes/no outcome (sales-related first) wins."""
    roles = roles or {}
    frames = dict(sorted(frames.items()))
    keys = _key_links(frames)
    if not keys:
        return None
    linked = sorted({l["left"] for l in keys} | {l["right"] for l in keys})
    pref = _pick_base(frames, keys, roles)
    base = max(linked, key=lambda n: (_funnel_score(frames, keys, n, roles), len(frames[n]), n == pref, [-ord(ch) for ch in n]))
    combined, steps, joined = _join(frames, keys, base)
    unlinked = [n for n in frames if n not in joined]
    text = (f"combined = {base} ({len(frames[base]):,} rows, one per row of {base})"
            + "".join(f"; + {s['table']} on {s['on']} ({s['how']}, {s['matched']:,} rows matched = {s['matched_share']:.0%})" for s in steps)
            + (f". Not linked: {', '.join(unlinked)}." if unlinked else "."))
    return {"base": base, "steps": steps, "unlinked": unlinked, "frame": combined, "text": text}
