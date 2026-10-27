"""Offline analysis engine used when no ANTHROPIC_API_KEY is configured.

It maps a question to one of a few built-in analysis recipes (overview, quality,
distribution, correlation, trend, group comparison, predictive model) and runs that
recipe in the same persistent Python worker the LLM agent uses. The recipes print lines
starting with "INSIGHT: " which are turned into the written answer.
"""
from __future__ import annotations

import re
from typing import Iterator

from .events import result_events
from .profiler import guess_target, task_type
from .sessions import Session

# ---------------------------------------------------------------------------
# Recipes (run inside the worker; `P` holds the parameters, `df` the dataset)
# ---------------------------------------------------------------------------
COMMON = '''
df = dfs[P["dataset"]]
CFG = P.get("cfg") or {}
BINS = int(CFG.get("hist_bins") or 0) or "auto"
NCAT = int(CFG.get("chart_max_categories", 8))

def say(s):
    print("INSIGHT: " + s)

def title_fig(fig, text):
    fig.suptitle(text, x=0.01, ha="left", fontweight="semibold")

def heatmap(corr, title):
    n = len(corr)
    size = min(10, max(4.5, 0.55 * n + 2))
    fig, ax = plt.subplots(figsize=(size, size * 0.85))
    sns.heatmap(corr, cmap="ds_div", vmin=-1, vmax=1, center=0, annot=n <= 12 and CFG.get("annotate_heatmaps", True), fmt=".2f",
                annot_kws={"size": 8}, linewidths=1, linecolor="#fcfcfb", square=True,
                cbar_kws={"shrink": 0.7}, ax=ax)
    ax.set_title(title)
    ax.grid(False)
    return fig

def top_pairs(corr):
    mask = np.triu(np.ones(corr.shape, dtype=bool), 1)
    pairs = corr.where(mask).stack().dropna()
    return pairs.reindex(pairs.abs().sort_values(ascending=False).index)

def fmt_p(p):
    return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"
'''

OVERVIEW = '''
num = P["numeric"]
cat = [c for c in P["categorical"] + P["boolean"] if 1 < df[c].nunique() <= 20]
dts = P["datetime"]
say(f"{len(df):,} rows and {df.shape[1]} columns: {len(num)} numeric, {len(cat)} categorical, {len(dts)} date/time.")
miss = df.isna().sum()
miss = miss[miss > 0].sort_values(ascending=False)
if len(miss):
    say(f"Missing values in {len(miss)} column(s); the most affected is '{miss.index[0]}' ({miss.iloc[0] / len(df):.1%} missing).")
else:
    say("No missing values.")
dup = int(df.duplicated().sum())
if dup:
    say(f"{dup:,} duplicate rows ({dup / len(df):.1%} of the data).")
if num:
    desc = df[num].describe().T[["count", "mean", "std", "min", "50%", "max"]].rename(columns={"50%": "median"}).round(3)
    show_table(desc, title="Numeric summary")
    skewed = [c for c in num if abs(df[c].skew()) > 1]
    if skewed:
        say("Strongly skewed: " + ", ".join(f"'{c}'" for c in skewed[:5]) + ". A log transform may help for modeling.")
    cols = num[:6]
    n = len(cols)
    ncols = min(3, n)
    nrows = -(-n // ncols)
    fig, axes = plt.subplots(nrows, ncols, figsize=(4.2 * ncols, 3 * nrows), squeeze=False)
    for ax, c in zip(axes.ravel(), cols):
        sns.histplot(df[c].dropna(), bins=BINS, ax=ax, color=PALETTE[0])
        ax.set_title(c)
        ax.set_xlabel("")
        ax.set_ylabel("")
    for ax in axes.ravel()[n:]:
        ax.set_visible(False)
    title_fig(fig, "Distributions of numeric columns")
    fig.tight_layout()
if cat:
    info = pd.DataFrame({
        "column": cat,
        "unique": [df[c].nunique() for c in cat],
        "most common": [str(df[c].mode().iloc[0]) for c in cat],
        "share": [f"{df[c].value_counts(normalize=True).iloc[0]:.0%}" for c in cat],
    })
    show_table(info, title="Categorical columns")
    cols = cat[:3]
    fig, axes = plt.subplots(1, len(cols), figsize=(4.4 * len(cols), 3.3), squeeze=False)
    for ax, c in zip(axes[0], cols):
        vc = df[c].astype(str).value_counts().head(NCAT).sort_values()
        ax.barh(vc.index, vc.values, color=PALETTE[0])
        ax.set_title(c)
        ax.grid(axis="x")
        ax.grid(axis="y", visible=False)
    fig.tight_layout()
if dts:
    d = df[dts[0]].dropna()
    say(f"'{dts[0]}' spans {d.min():%Y-%m-%d} to {d.max():%Y-%m-%d}.")
if len(num) >= 3:
    corr = df[num].corr(method=CFG.get("correlation", "pearson"))
    heatmap(corr, "Correlation between numeric columns")
    pairs = top_pairs(corr)
    if len(pairs) and abs(pairs.iloc[0]) >= 0.5:
        (a, b), r = pairs.index[0], pairs.iloc[0]
        say(f"Strongest linear relationship: '{a}' and '{b}' (r = {r:.2f}).")
'''

QUALITY = '''
n = len(df)
miss = df.isna().sum()
fixed = {c["column"]: c for c in P.get("cleaning", []) if c["action"] != "left blank"}   # handled at upload
for c, ch in fixed.items():
    if c in miss.index:
        miss[c] += ch["cells"]
miss = miss[miss > 0].sort_values(ascending=False)
if len(miss):
    what = [("filled with " + fixed[c]["value"]) if c in fixed and fixed[c]["action"] == "filled"
            else "rows removed" if c in fixed else "left blank" for c in miss.index]
    tbl = pd.DataFrame({"column": miss.index, "missing at upload": miss.values, "percent": (100 * miss.values / n).round(2), "what Backstory did": what})
    show_table(tbl, title="Missing values by column")
    top = miss.head(15).sort_values()
    fig, ax = plt.subplots(figsize=(7, max(2.5, 0.35 * len(top) + 1.2)))
    ax.barh(top.index, 100 * top.values / n, color=PALETTE[0])
    ax.set_title("Share of missing values (%)")
    ax.grid(axis="x")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    say(f"{len(miss)} of {df.shape[1]} columns have missing values; worst is '{miss.index[0]}' at {miss.iloc[0] / n:.1%}.")
else:
    say("No missing values in any column.")
dup = int(df.duplicated().sum())
say(f"{dup:,} exact duplicate rows." if dup else "No duplicate rows.")
const = [c for c in df.columns if df[c].nunique(dropna=True) <= 1]
if const:
    say("Constant columns (no information): " + ", ".join(f"'{c}'" for c in const[:6]) + ".")
ids = P.get("ids", [])
if ids:
    say("Identifier-like columns (exclude from models): " + ", ".join(f"'{c}'" for c in ids[:6]) + ".")
rows = []
for c in P["numeric"]:
    s = df[c].dropna()
    if len(s) < 8:
        continue
    q1, q3 = s.quantile([0.25, 0.75])
    iqr = q3 - q1
    k = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
    if k:
        rows.append({"column": c, "outliers (IQR rule)": k, "percent": round(100 * k / len(s), 2)})
if rows:
    out = pd.DataFrame(rows).sort_values("outliers (IQR rule)", ascending=False)
    show_table(out, title="Potential outliers")
    say(f"Potential outliers in {len(out)} numeric column(s); most in '{out.iloc[0]['column']}' ({out.iloc[0]['percent']}% of values).")
'''

DISTRIBUTION = '''
focus = [c for c in P["focus"] if c in P["numeric"] or c in P["categorical"] + P["boolean"]]
if not focus:
    focus = P["numeric"][:4] or (P["categorical"] + P["boolean"])[:3]
for c in focus[:4]:
    if c in P["numeric"]:
        s = df[c].dropna()
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 3.4), gridspec_kw={"width_ratios": [2.2, 1]})
        sns.histplot(s, bins=BINS, kde=True, ax=a1, color=PALETTE[0])
        a1.set_title(f"Distribution of {c}")
        a1.set_xlabel("")
        sns.boxplot(y=s, ax=a2, color=PALETTE[0], width=0.45, fliersize=3)
        a2.set_title("Spread")
        a2.set_ylabel("")
        a2.grid(axis="y")
        fig.tight_layout()
        q1, q3 = s.quantile([0.25, 0.75])
        iqr = q3 - q1
        k = int(((s < q1 - 1.5 * iqr) | (s > q3 + 1.5 * iqr)).sum())
        shape = "right-skewed" if s.skew() > 1 else "left-skewed" if s.skew() < -1 else "roughly symmetric"
        say(f"'{c}': mean {s.mean():.3g}, median {s.median():.3g}, std {s.std():.3g}; {shape} (skew {s.skew():.2f}); {k} outliers by the IQR rule.")
        n_miss = int(df[c].isna().sum())
        say(f"'{c}': the middle 50% of values lie between {q1:.3g} and {q3:.3g}; " + (f"{n_miss:,} missing ({n_miss / len(df):.1%})." if n_miss else "no missing values."))
    else:
        vc = df[c].astype(str).value_counts()
        fig, ax = plt.subplots(figsize=(7, max(2.6, 0.38 * min(len(vc), 12) + 1.2)))
        top = vc.head(12).sort_values()
        ax.barh(top.index, top.values, color=PALETTE[0])
        ax.set_title(f"Counts of {c}")
        ax.grid(axis="x")
        ax.grid(axis="y", visible=False)
        fig.tight_layout()
        say(f"'{c}': {len(vc)} distinct values; most common is '{vc.index[0]}' ({vc.iloc[0] / vc.sum():.0%}).")
'''

CORRELATION = '''
num = P["numeric"]
if len(num) < 2:
    say("At least two numeric columns are needed to compute correlations.")
else:
    method = "spearman" if P.get("rank") else CFG.get("correlation", "pearson")
    corr = df[num].corr(method=method)
    heatmap(corr, f"{method.title()} correlation")
    pairs = top_pairs(corr)
    TOPN = int(CFG.get("top_pairs", 5))
    tbl = pd.DataFrame({"variable 1": [a for a, b in pairs.index[:TOPN]], "variable 2": [b for a, b in pairs.index[:TOPN]], "r": pairs.values[:TOPN].round(3)})
    show_table(tbl, title="Strongest pairs")
    (a, b), r = pairs.index[0], pairs.iloc[0]
    say(f"Strongest relationship: '{a}' and '{b}' (r = {r:.2f}, {method}).")
    strong = int((pairs.abs() >= 0.7).sum())
    say(f"{strong} pair(s) have |r| of at least 0.7; highly correlated predictors can make linear models unstable." if strong else "No pair of numeric columns has |r| of 0.7 or more.")
    tgt = P.get("target")
    if tgt in num:
        tc = corr[tgt].drop(tgt).sort_values(key=abs).tail(10)
        fig, ax = plt.subplots(figsize=(7, max(2.6, 0.38 * len(tc) + 1.2)))
        ax.barh(tc.index, tc.values, color=[PALETTE[0] if v >= 0 else PALETTE[1] for v in tc.values])
        ax.axvline(0, color="#c3c2b7", linewidth=1)
        ax.set_title(f"Correlation with {tgt}")
        ax.grid(axis="x")
        ax.grid(axis="y", visible=False)
        fig.tight_layout()
        best = tc.abs().idxmax()
        say(f"Most associated with '{tgt}': '{best}' (r = {tc[best]:.2f}).")
    say("Correlation measures association, not causation.")
'''

TREND = '''
date, measure, group, agg = P["date"], P["measure"], P.get("group"), P["agg"]
d = df.dropna(subset=[date]).sort_values(date)
span = (d[date].max() - d[date].min()).days
rule = "MS" if span > 120 else "W" if span > 30 else "D"
unit = {"MS": "month", "W": "week", "D": "day"}[rule]
label = f"{agg} of {measure}" if measure else "row count"
if measure is None:
    d = d.assign(_n=1)
    measure_col, agg_use = "_n", "sum"
else:
    measure_col, agg_use = measure, agg
if group:
    keep = d[group].astype(str).value_counts().head(NCAT).index
    g = d[d[group].astype(str).isin(keep)].assign(**{group: lambda x: x[group].astype(str)})
    wide = g.groupby([pd.Grouper(key=date, freq=rule), group])[measure_col].agg(agg_use).unstack()
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    for i, col in enumerate(wide.columns):
        ax.plot(wide.index, wide[col], label=col, color=PALETTE[i % 8])
    ax.legend(title=group, loc="upper left", bbox_to_anchor=(1.01, 1))
    ax.set_title(f"{label.capitalize()} per {unit}, by {group}")
    fig.tight_layout()
    totals = wide.sum().sort_values(ascending=False)
    say(f"By {group}, '{totals.index[0]}' contributes the most overall.")
series = d.set_index(date)[measure_col].resample(rule).agg(agg_use)
series = series[series.index.notna()]
if not group:
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    ax.plot(series.index, series.values, color=PALETTE[0], marker="o" if len(series) <= 36 else None)
    ax.set_title(f"{label.capitalize()} per {unit}")
    fig.tight_layout()
x = np.arange(len(series))
if len(series) >= 3:
    slope = np.polyfit(x, series.values.astype(float), 1)[0]
    direction = "upward" if slope > 0 else "downward"
    say(f"Overall {direction} trend: about {slope:+.3g} per {unit} (linear fit over {len(series)} {unit}s).")
peak = series.idxmax()
low = series.idxmin()
say(f"Peak {unit}: {peak:%Y-%m-%d} ({series.max():,.4g}); lowest: {low:%Y-%m-%d} ({series.min():,.4g}).")
if len(series) >= 24 and rule == "MS":
    by_month = d.assign(_m=d[date].dt.month).groupby("_m")[measure_col].agg(agg_use)
    say(f"Seasonality hint: month {int(by_month.idxmax())} is strongest, month {int(by_month.idxmin())} is weakest.")
'''

COMPARE = '''
group, measure = P["group"], P["measure"]
def _yes_no(c):
    return c not in P["numeric"] and df[c].dropna().nunique() == 2
if _yes_no(group) and not _yes_no(measure) and measure not in P["numeric"]:
    group, measure = measure, group   # "how does churn differ by contract": the yes/no column is the result
d = df[[group, measure]].dropna()
d[group] = d[group].astype(str)
order_all = d[group].value_counts().index.tolist()
if len(order_all) > 12:
    d = d[d[group].isin(order_all[:12])]
    say(f"'{group}' has {len(order_all)} groups; showing the 12 largest.")
if measure in P["numeric"]:
    summary = d.groupby(group)[measure].agg(["count", "mean", "median", "std"]).round(3).sort_values("mean", ascending=False)
    show_table(summary, title=f"{measure} by {group}")
    order = summary.index.tolist()
    fig, ax = plt.subplots(figsize=(8, max(3, 0.45 * len(order) + 1.5)))
    sns.barplot(data=d, y=group, x=measure, order=order, errorbar=("ci", 95), color=PALETTE[0], ax=ax)
    ax.set_title(f"Mean {measure} by {group} (95% CI)")
    ax.set_ylabel("")
    ax.grid(axis="x")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    hi, lo = summary.index[0], summary.index[-1]
    say(f"Highest mean {measure}: '{hi}' ({summary.loc[hi, 'mean']:.4g}); lowest: '{lo}' ({summary.loc[lo, 'mean']:.4g}).")
    samples = [g[measure].values for _, g in d.groupby(group) if len(g) > 1]
    if len(samples) == 2:
        t, p = stats.ttest_ind(samples[0], samples[1], equal_var=False)
        pooled = np.sqrt((samples[0].var(ddof=1) + samples[1].var(ddof=1)) / 2)
        dval = (samples[0].mean() - samples[1].mean()) / pooled if pooled else float("nan")
        say(f"Welch t-test: t = {t:.2f}, {fmt_p(p)}; Cohen's d = {dval:.2f}.")
    elif len(samples) > 2:
        h, p = stats.kruskal(*samples)
        grand = d[measure].mean()
        ssb = sum(len(s) * (s.mean() - grand) ** 2 for s in samples)
        sst = ((d[measure] - grand) ** 2).sum()
        say(f"Kruskal-Wallis test across {len(samples)} groups: H = {h:.2f}, {fmt_p(p)}; eta-squared = {ssb / sst:.3f}.")
elif _yes_no(measure):
    # a yes/no result: the rate per group, with group sizes and 95% ranges, in plain numbers
    vals = d[measure].astype(str)
    pos = next((v for v in vals.unique() if v.lower() in ("yes", "true", "1", "y", "churned", "converted")), vals.value_counts().index[-1])
    y = (vals == pos).astype(int)
    g = y.groupby(d[group]).agg(["size", "sum"]).rename(columns={"size": "n", "sum": "yes"})
    g["rate"] = g["yes"] / g["n"]
    z = 1.96
    g["low"] = (g.rate + z * z / (2 * g.n) - z * np.sqrt(g.rate * (1 - g.rate) / g.n + z * z / (4 * g.n ** 2))) / (1 + z * z / g.n)
    g["high"] = (g.rate + z * z / (2 * g.n) + z * np.sqrt(g.rate * (1 - g.rate) / g.n + z * z / (4 * g.n ** 2))) / (1 + z * z / g.n)
    g = g.sort_values("rate", ascending=False)
    overall = y.mean()
    show_table(pd.DataFrame({group: g.index, "customers": g.n.values, f"{measure} = {pos}": g.yes.values,
                             "rate %": (100 * g.rate).round(1).values, "95% range %": [f"{100 * a:.1f}-{100 * b:.1f}" for a, b in zip(g.low, g.high)]}),
               title=f"{measure} rate by {group}")
    fig, ax = plt.subplots(figsize=(8, max(2.6, 0.5 * len(g) + 1.4)))
    yy = list(range(len(g)))[::-1]
    ax.barh(yy, 100 * g.rate.values, color=PALETTE[0], height=0.6)
    ax.errorbar(100 * g.rate.values, yy, xerr=[100 * (g.rate - g.low).values, 100 * (g.high - g.rate).values], fmt="none", ecolor="#5c6672", capsize=0)
    ax.axvline(100 * overall, color="#ea7a1a", linestyle="--", linewidth=1.2)
    ax.set_yticks(yy, [f"{k}  (n={n:,})" for k, n in zip(g.index, g.n)])
    ax.set_xlabel(f"% with {measure} = {pos} (line = overall {100 * overall:.1f}%)")
    hi, lo = g.index[0], g.index[-1]
    ax.set_title(f"{hi} has the highest {measure} rate: {100 * g.rate[hi]:.1f}% vs {100 * g.rate[lo]:.1f}% for {lo}")
    ax.grid(axis="x")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    ratio = g.rate[hi] / g.rate[lo] if g.rate[lo] else float("inf")
    say(f"{hi}: {100 * g.rate[hi]:.1f}% {measure} = {pos} ({g.yes[hi]:,} of {g.n[hi]:,}), against {100 * g.rate[lo]:.1f}% for {lo} ({g.yes[lo]:,} of {g.n[lo]:,}): {ratio:.1f} times as high. Overall: {100 * overall:.1f}%.")
    sep = g.low[hi] > g.high[lo]
    say(("The 95% ranges don't overlap, so the gap is real, not noise." if sep else "The 95% ranges overlap: treat the gap as a lead to test, not a proven difference.")
        + f" ({len(g)} groups; smallest has {g.n.min():,} customers.)")
    extra = int(round((g.rate[hi] - overall) * g.n[hi]))
    if extra > 0:
        say(f"Sizing it: {hi} produces about {extra:,} more '{pos}' outcomes than it would at the overall rate ({g.n[hi]:,} customers × {100 * (g.rate[hi] - overall):.1f} points). That is the size of the prize (or the problem) this split points to.")
else:
    tab = pd.crosstab(d[group], d[measure])
    pct = (tab.div(tab.sum(axis=1), axis=0) * 100).round(1)
    show_table(pct.reset_index(), title=f"{measure} mix within each {group} (%)")
    if pct.shape[1] <= 8:
        fig, ax = plt.subplots(figsize=(8, max(3, 0.5 * len(pct) + 1.6)))
        left = np.zeros(len(pct))
        for i, col in enumerate(pct.columns):
            ax.barh(pct.index, pct[col].values, left=left, color=PALETTE[i % 8], label=str(col), edgecolor="#fcfcfb", linewidth=2)
            left += pct[col].values
        ax.set_xlim(0, 100)
        ax.set_title(f"{measure} by {group} (% of rows)")
        ax.legend(title=measure, loc="upper left", bbox_to_anchor=(1.01, 1))
        ax.grid(axis="x")
        ax.grid(axis="y", visible=False)
        fig.tight_layout()
    chi2, p, dof, _ = stats.chi2_contingency(tab)
    v = np.sqrt(chi2 / (tab.values.sum() * (min(tab.shape) - 1))) if min(tab.shape) > 1 else float("nan")
    say(f"Chi-squared test of independence: chi2 = {chi2:.1f}, {fmt_p(p)}; Cramer's V = {v:.2f}.")
    focus_col = pct.columns[-1]
    top = pct[focus_col].idxmax()
    say(f"Highest share of '{focus_col}': '{top}' ({pct.loc[top, focus_col]:.1f}%).")
'''

MODEL = '''
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import (HistGradientBoostingClassifier, HistGradientBoostingRegressor,
                              RandomForestClassifier, RandomForestRegressor)
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Lasso, LinearRegression, LogisticRegression, Ridge
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, mean_absolute_error,
                             mean_squared_error, r2_score, roc_auc_score, roc_curve, get_scorer)
from sklearn.model_selection import (KFold, RandomizedSearchCV, GridSearchCV, RepeatedKFold, RepeatedStratifiedKFold,
                                     StratifiedKFold, cross_val_score, train_test_split)
from sklearn.naive_bayes import GaussianNB
from sklearn.neighbors import KNeighborsClassifier, KNeighborsRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MinMaxScaler, OneHotEncoder, OrdinalEncoder, RobustScaler, StandardScaler
from sklearn.svm import SVC, SVR
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

C = P.get("cfg") or {}
seed = int(C.get("random_state", 42))
target = P["target"]
task = P["task"] if C.get("task", "auto") == "auto" else C["task"]
steps_done = []

data = df.dropna(subset=[target]).copy()
if C.get("drop_duplicates"):
    before = len(data); data = data.drop_duplicates(); steps_done.append(f"{before - len(data):,} duplicate rows dropped")
cap = int(C.get("sample_rows_max", 50000))
if len(data) > cap:
    data = data.sample(cap, random_state=seed)
    say(f"Used a random sample of {cap:,} rows (Analyst settings: max rows).")
excl = {c.strip() for c in str(C.get("exclude_columns", "")).split(",") if c.strip()}
miss_cut = C.get("drop_column_missing_pct", 60) / 100
too_missing = [c for c in data.columns if c != target and data[c].isna().mean() > miss_cut]
max_cat = int(C.get("max_categories", 50))
feat_num = [c for c in P["numeric"] if c != target and c not in excl and c not in too_missing]
feat_cat = [c for c in P["categorical"] + P["boolean"] if c != target and c not in excl and c not in too_missing and df[c].nunique() <= max_cat]
for c in feat_cat:
    data[c] = data[c].astype(str).where(data[c].notna(), None)
rare = C.get("rare_category_pct", 0) / 100
if rare > 0:
    for c in feat_cat:
        share = data[c].value_counts(normalize=True)
        data[c] = data[c].where(~data[c].isin(share[share < rare].index), "Other")
if C.get("missing_numeric") == "drop_rows" and feat_num:
    data = data.dropna(subset=feat_num)
if C.get("missing_categorical") == "drop_rows" and feat_cat:
    data = data.dropna(subset=feat_cat)
out_rule = C.get("outliers", "keep")
for c in feat_num:
    s = data[c]
    if out_rule in ("clip_iqr", "remove_iqr"):
        q1, q3 = s.quantile([0.25, 0.75]); lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
    elif out_rule == "clip_1_99_pct":
        lo, hi = s.quantile([0.01, 0.99])
    else:
        continue
    if out_rule == "remove_iqr":
        data = data[s.isna() | s.between(lo, hi)]
    else:
        data[c] = s.clip(lo, hi)
if C.get("log_skewed"):
    for c in feat_num:
        if data[c].min() >= 0 and abs(data[c].skew()) > 1:
            data[c] = np.log1p(data[c])
X = data[feat_num + feat_cat]
y = data[target].astype(str) if task == "classification" else pd.to_numeric(data[target], errors="coerce")
if task == "regression":
    keep = y.notna(); X, y = X[keep], y[keep]
if X.shape[1] == 0:
    raise ValueError("No usable feature columns for modeling.")

num_imp = {"median": SimpleImputer(strategy="median"), "mean": SimpleImputer(strategy="mean"),
           "zero": SimpleImputer(strategy="constant", fill_value=0), "drop_rows": SimpleImputer(strategy="median"),
           "median_plus_indicator": SimpleImputer(strategy="median", add_indicator=True)}[C.get("missing_numeric", "median")]
cat_imp = (SimpleImputer(strategy="constant", fill_value="Missing") if C.get("missing_categorical") == "missing_category"
           else SimpleImputer(strategy="most_frequent"))
scaler = {"standard": StandardScaler(), "minmax": MinMaxScaler(), "robust": RobustScaler(), "none": "passthrough"}[C.get("scaling", "standard")]
encoder = (OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1) if C.get("encoding") == "ordinal"
           else OneHotEncoder(handle_unknown="ignore", sparse_output=False))
pre = ColumnTransformer([
    ("num", Pipeline([("imp", num_imp), ("sc", scaler)]), feat_num),
    ("cat", Pipeline([("imp", cat_imp), ("enc", encoder)]), feat_cat),
])

imb = C.get("imbalance", "none")
cw = "balanced" if imb == "class_weight_balanced" else None
if task == "classification":
    classes = sorted(y.unique())
    pos = next((c for c in classes if c.lower() in ("yes", "true", "1", "y", "positive")), classes[-1])
    binary = len(classes) == 2
    catalog = {
        "baseline": ("Baseline (most common class)", DummyClassifier(strategy="prior")),
        "logistic": ("Logistic regression", LogisticRegression(max_iter=2000, class_weight=cw)),
        "decision_tree": ("Decision tree", DecisionTreeClassifier(max_depth=6, random_state=seed, class_weight=cw)),
        "random_forest": ("Random forest", RandomForestClassifier(n_estimators=200, random_state=seed, n_jobs=1, class_weight=cw)),
        "gradient_boosting": ("Gradient boosting", HistGradientBoostingClassifier(random_state=seed, class_weight=cw)),
        "knn": ("k-nearest neighbours", KNeighborsClassifier()),
        "naive_bayes": ("Naive Bayes", GaussianNB()),
        "svm": ("Support vector machine", SVC(probability=True, random_state=seed, class_weight=cw)),
    }
    wanted = C.get("models_classification") or ["baseline", "logistic", "gradient_boosting"]
    m = C.get("metric_classification", "auto")
    key, scoring = {"auto": ("ROC AUC", "roc_auc") if binary else ("F1 (macro)", "f1_macro"), "roc_auc": ("ROC AUC", "roc_auc"),
                    "f1": ("F1", "f1" if binary else "f1_macro"), "accuracy": ("accuracy", "accuracy"),
                    "balanced_accuracy": ("balanced accuracy", "balanced_accuracy"), "precision": ("precision", "precision" if binary else "precision_macro"),
                    "recall": ("recall", "recall" if binary else "recall_macro"), "average_precision": ("average precision", "average_precision")}[m]
    if not binary and scoring in ("roc_auc", "average_precision"):
        key, scoring = "F1 (macro)", "f1_macro"
else:
    catalog = {
        "baseline": ("Baseline (predict the mean)", DummyRegressor()),
        "linear": ("Linear regression", LinearRegression()),
        "ridge": ("Ridge regression", Ridge(alpha=1.0)),
        "lasso": ("Lasso regression", Lasso(alpha=0.01, max_iter=5000)),
        "decision_tree": ("Decision tree", DecisionTreeRegressor(max_depth=6, random_state=seed)),
        "random_forest": ("Random forest", RandomForestRegressor(n_estimators=200, random_state=seed, n_jobs=1)),
        "gradient_boosting": ("Gradient boosting", HistGradientBoostingRegressor(random_state=seed)),
        "knn": ("k-nearest neighbours", KNeighborsRegressor()),
        "svm": ("Support vector machine", SVR()),
    }
    wanted = C.get("models_regression") or ["baseline", "ridge", "gradient_boosting"]
    key, scoring = {"r2": ("R2", "r2"), "rmse": ("RMSE", "neg_root_mean_squared_error"), "mae": ("MAE", "neg_mean_absolute_error")}[C.get("metric_regression", "r2")]
wanted = ["baseline"] + [w for w in wanted if w != "baseline"]   # always compare against a baseline, listed first
models = {catalog[k][0]: catalog[k][1] for k in wanted if k in catalog}
lower_better = key in ("RMSE", "MAE")

# ---- partition: test (and optional validation) ----
test_pct, val_pct = C.get("test_pct", 20) / 100, C.get("validation_pct", 0) / 100
split = C.get("split_method", "stratified")
date_col = next((c for c in df.columns if str(df[c].dtype).startswith("datetime")), None)
if split == "time_based" and date_col:
    order = data.loc[X.index, date_col].sort_values(kind="stable").index
    n_te = int(len(order) * test_pct); n_va = int(len(order) * val_pct)
    tr_idx, va_idx, te_idx = order[: len(order) - n_te - n_va], order[len(order) - n_te - n_va: len(order) - n_te], order[len(order) - n_te:]
    Xtr, ytr, Xte, yte = X.loc[tr_idx], y.loc[tr_idx], X.loc[te_idx], y.loc[te_idx]
    Xva, yva = (X.loc[va_idx], y.loc[va_idx]) if n_va else (None, None)
    split_text = f"time-based on '{date_col}' (oldest rows train, newest test)"
else:
    if split == "time_based":
        split = "stratified"
    strat = y if (task == "classification" and split == "stratified") else None
    try:
        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=test_pct, random_state=seed, stratify=strat)
    except ValueError:
        Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=test_pct, random_state=seed); strat = None
    Xva = yva = None
    if val_pct:
        st2 = ytr if strat is not None else None
        Xtr, Xva, ytr, yva = train_test_split(Xtr, ytr, test_size=val_pct / (1 - test_pct), random_state=seed, stratify=st2)
    split_text = "stratified by the outcome" if strat is not None else "random"
if task == "classification" and binary and imb in ("undersample_majority", "oversample_minority"):
    counts = ytr.value_counts(); big, small = counts.idxmax(), counts.idxmin()
    if imb == "undersample_majority":
        keep = pd.concat([ytr[ytr == small], ytr[ytr == big].sample(counts.min(), random_state=seed)]).index
    else:
        keep = pd.concat([ytr[ytr == big], ytr[ytr == small].sample(counts.max(), replace=True, random_state=seed)]).index
    Xtr, ytr = Xtr.loc[keep], ytr.loc[keep]
    steps_done.append(f"training rows rebalanced ({imb.replace('_', ' ')}): {len(ytr):,} rows")

def score_on(pipe, Xs, ys):
    """The chosen metric on one data part (higher is better; RMSE/MAE returned as positive numbers)."""
    from sklearn import metrics as M
    if task == "regression":
        p_ = pipe.predict(Xs)
        return {"r2": M.r2_score, "neg_root_mean_squared_error": lambda a, b: M.mean_squared_error(a, b) ** 0.5,
                "neg_mean_absolute_error": M.mean_absolute_error}[scoring](ys, p_)
    if binary:
        pr = pipe.predict_proba(Xs)[:, list(pipe.classes_).index(pos)]
        yb, pb = (ys == pos).astype(int), (pr >= 0.5).astype(int)
        return {"roc_auc": lambda: M.roc_auc_score(yb, pr), "average_precision": lambda: M.average_precision_score(yb, pr),
                "f1": lambda: M.f1_score(yb, pb), "precision": lambda: M.precision_score(yb, pb, zero_division=0),
                "recall": lambda: M.recall_score(yb, pb), "accuracy": lambda: M.accuracy_score(yb, pb),
                "balanced_accuracy": lambda: M.balanced_accuracy_score(yb, pb), "f1_macro": lambda: M.f1_score(yb, pb, average="macro")}[scoring]()
    p_ = pipe.predict(Xs)
    return {"accuracy": M.accuracy_score, "balanced_accuracy": M.balanced_accuracy_score,
            "precision_macro": lambda a, b: M.precision_score(a, b, average="macro", zero_division=0),
            "recall_macro": lambda a, b: M.recall_score(a, b, average="macro", zero_division=0)}.get(
        scoring, lambda a, b: M.f1_score(a, b, average="macro"))(ys, p_)

cv_y = (y == pos).astype(int) if task == "classification" and binary else y
k, reps, shuf = int(C.get("cv_folds", 5)), int(C.get("cv_repeats", 1)), bool(C.get("cv_shuffle", True))
if reps > 1:
    folds = (RepeatedStratifiedKFold if task == "classification" else RepeatedKFold)(n_splits=k, n_repeats=reps, random_state=seed)
else:
    folds = (StratifiedKFold if task == "classification" else KFold)(n_splits=k, shuffle=shuf, random_state=seed if shuf else None)
Xcv, ycv = pd.concat([Xtr] + ([Xva] if Xva is not None else [])), cv_y.loc[pd.concat([Xtr] + ([Xva] if Xva is not None else [])).index]

rows, fitted, cv_all = [], {}, {}
for name, est in models.items():
    pipe = Pipeline([("pre", pre), ("model", clone(est))])
    cvs = cross_val_score(pipe, Xcv, ycv, cv=folds, scoring=scoring)
    cv_all[name] = -cvs if lower_better else cvs
    pipe.fit(Xtr, ytr)
    fitted[name] = pipe
    row = {"model": name, f"CV {key} (mean)": round(cv_all[name].mean(), 3), "CV spread (std)": round(cv_all[name].std(), 3)}
    if Xva is not None:
        row[f"Validation {key}"] = round(score_on(pipe, Xva, yva), 3)
    row[f"Test {key}"] = round(score_on(pipe, Xte, yte), 3)
    rows.append(row)
res = pd.DataFrame(rows)
sel = C.get("select_on", "cross_validation")
col = {"cross_validation": f"CV {key} (mean)", "validation_set": f"Validation {key}", "test_set": f"Test {key}"}.get(sel)
if col not in res.columns:
    sel, col = "cross_validation", f"CV {key} (mean)"
cand = res.iloc[1:] if len(res) > 1 else res
best_name = cand.sort_values(col, ascending=lower_better).iloc[0]["model"]

tuned = "library defaults (no search)"
grids = {"Logistic regression": {"model__C": [0.01, 0.1, 1, 10]}, "Ridge regression": {"model__alpha": [0.1, 1, 10, 100]},
         "Lasso regression": {"model__alpha": [0.001, 0.01, 0.1, 1]},
         "Random forest": {"model__max_depth": [None, 6, 12], "model__min_samples_leaf": [1, 5, 20]},
         "Gradient boosting": {"model__learning_rate": [0.03, 0.1, 0.3], "model__max_leaf_nodes": [15, 31, 63]},
         "Decision tree": {"model__max_depth": [3, 6, 10, None]}, "k-nearest neighbours": {"model__n_neighbors": [5, 15, 31]},
         "Support vector machine": {"model__C": [0.3, 1, 3]}}
if C.get("tuning", "none") != "none" and best_name in grids:
    base = Pipeline([("pre", pre), ("model", clone(models[best_name]))])
    if C["tuning"] == "grid_search":
        search = GridSearchCV(base, grids[best_name], cv=folds, scoring=scoring)
    else:
        search = RandomizedSearchCV(base, grids[best_name], n_iter=min(int(C.get("tuning_iterations", 20)), int(np.prod([len(v) for v in grids[best_name].values()]))),
                                    cv=folds, scoring=scoring, random_state=seed)
    search.fit(Xtr, cv_y.loc[Xtr.index])   # same 0/1 labels as cross-validation
    fitted[best_name] = clone(base).set_params(**search.best_params_).fit(Xtr, ytr)
    tuned = f"{C['tuning'].replace('_', ' ')} over " + ", ".join(f"{p.split('__')[1]} {v}" for p, v in grids[best_name].items()) + \\
            "; chose " + ", ".join(f"{p.split('__')[1]} = {v}" for p, v in search.best_params_.items())
best = fitted[best_name]
best_val = score_on(best, Xte, yte)
base_val = res.iloc[0][f"Test {key}"]
show_table(res, title=f"Models considered ({k}-fold CV" + (f" x{reps}" if reps > 1 else "") + (", validation" if Xva is not None else "") + ", held-out test)")
say(f"{best_name} is the best model for predicting '{target}': test {key} = {best_val:.3f} versus {base_val:.3f} for the baseline" + (" (scored at the 0.50 threshold)." if task == "classification" and binary else "."))
say(f"{k}-fold cross-validation {key}: {cv_all[best_name].mean():.3f} +/- {cv_all[best_name].std():.3f}.")

thr = float(C.get("threshold", 0.5))
fig, axes = plt.subplots(1, 2, figsize=(10, 4))
if task == "classification":
    if binary:
        proba = best.predict_proba(Xte)[:, list(best.classes_).index(pos)]
        if C.get("optimise_threshold"):   # chosen on validation rows (or out-of-fold training rows), never on the test set
            from sklearn.model_selection import cross_val_predict
            if Xva is not None:
                pt, yt = best.predict_proba(Xva)[:, list(best.classes_).index(pos)], (yva == pos).astype(int)
            else:
                pt = cross_val_predict(clone(best), Xtr, ytr, cv=(StratifiedKFold(n_splits=k, shuffle=True, random_state=seed)), method="predict_proba")[:, list(best.classes_).index(pos)]
                yt = (ytr == pos).astype(int)
            grid = np.linspace(0.05, 0.95, 91)
            thr = float(grid[np.argmax([f1_score(yt, (pt >= t).astype(int)) for t in grid])])
            steps_done.append(f"threshold {thr:.2f} chosen to maximise F1 on " + ("validation rows" if Xva is not None else "out-of-fold training rows"))
        neg = next(c for c in classes if c != pos)
        pred = np.where(proba >= thr, pos, neg)
    else:
        pred = best.predict(Xte)
    cm = confusion_matrix(yte, pred, labels=classes)
    sns.heatmap(cm, annot=True, fmt="d", cmap="ds_seq", cbar=False, xticklabels=classes, yticklabels=classes, ax=axes[0], linewidths=1, linecolor="#fcfcfb")
    axes[0].set_title("Confusion matrix (test set)")
    axes[0].set_xlabel("Predicted")
    axes[0].set_ylabel("Actual")
    axes[0].grid(False)
    if binary:
        fpr, tpr, _ = roc_curve((yte == pos).astype(int), proba)
        axes[1].plot(fpr, tpr, color=PALETTE[0])
        axes[1].plot([0, 1], [0, 1], color="#c3c2b7", linestyle="--")
        axes[1].set_title(f"ROC curve (AUC {roc_auc_score((yte == pos).astype(int), proba):.2f})")
        axes[1].set_xlabel("False positive rate")
        axes[1].set_ylabel("True positive rate")
        axes[1].grid(True)
    else:
        axes[1].set_visible(False)
    test_extra = f"accuracy {accuracy_score(yte, pred):.3f}, F1 (macro) {f1_score(yte, pred, average='macro'):.3f}" + (f" at threshold {thr:.2f}" if binary else "")
    shares = y.value_counts(normalize=True)
    say(f"Class balance: " + ", ".join(f"{k_} {v:.0%}" for k_, v in shares.items()) + (". Accuracy alone can mislead when classes are imbalanced." if shares.max() > 0.7 else "."))
else:
    pred = best.predict(Xte)
    axes[0].scatter(yte, pred, s=12, alpha=0.5, color=PALETTE[0])
    lims = [min(yte.min(), pred.min()), max(yte.max(), pred.max())]
    axes[0].plot(lims, lims, color="#c3c2b7", linestyle="--")
    axes[0].set_title("Predicted vs actual (test set)")
    axes[0].set_xlabel("Actual")
    axes[0].set_ylabel("Predicted")
    axes[0].grid(True)
    axes[1].hist(yte - pred, bins=30, color=PALETTE[0])
    axes[1].set_title("Residuals")
    test_extra = f"R2 {r2_score(yte, pred):.3f}, RMSE {mean_squared_error(yte, pred) ** 0.5:,.3f}, MAE {mean_absolute_error(yte, pred):,.3f}"
fig.tight_layout()

top3 = []
imp_mode = C.get("importance", "permutation")
if imp_mode != "none":
    if imp_mode == "model_based" and hasattr(best[-1], "feature_importances_"):
        names = best[:-1].get_feature_names_out()
        imp = pd.Series(best[-1].feature_importances_, index=names).sort_values().tail(int(C.get("top_features", 10)))
        how = "model-based importance"
    else:
        Xs = Xte.sample(min(len(Xte), 2000), random_state=seed)
        pi = permutation_importance(best, Xs, yte.loc[Xs.index], n_repeats=int(C.get("importance_repeats", 5)), random_state=seed, n_jobs=1)
        imp = pd.Series(pi.importances_mean, index=X.columns).sort_values().tail(int(C.get("top_features", 10)))
        how = "permutation importance"
    fig, ax = plt.subplots(figsize=(7, max(2.6, 0.38 * len(imp) + 1.2)))
    ax.barh(imp.index, imp.values, color=PALETTE[0])
    ax.set_title(f"Most important features ({how})")
    ax.grid(axis="x")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    top3 = imp.sort_values(ascending=False).head(3).index.tolist()
    say("Most influential features: " + ", ".join(f"'{c}'" for c in top3) + ".")
    say("Check that none of the top features is derived from the target, which would be data leakage. Importance shows predictive value, not cause.")

# Model report: every step an analyst needs to check or repeat the model
dropped = [c for c in df.columns if c not in feat_num + feat_cat + [target]]
runner = sorted(((res.set_index("model").loc[n, col], n) for n in models if n != best_name and not n.startswith("Baseline")), reverse=not lower_better)
say("**Model report** (every step, so an analyst can check or repeat it; settings from Analyst settings):")
say(f"1. Goal and target: predict '{target}' ({task}" + (f", positive class '{pos}'" if task == "classification" else "") + ").")
say(f"2. Data preparation: {len(X):,} rows used ({len(df) - len(X):,} dropped: missing target, sampling or settings); {len(feat_num)} numeric and {len(feat_cat)} category features. "
    f"Excluded: {', '.join(dropped[:12]) or 'none'}" + (f" (more than {miss_cut:.0%} missing: {', '.join(too_missing)})" if too_missing else "") +
    f". Missing numbers: {C.get('missing_numeric', 'median').replace('_', ' ')}; missing categories: {C.get('missing_categorical', 'most_frequent').replace('_', ' ')}; "
    f"outliers: {out_rule.replace('_', ' ')}; scaling: {C.get('scaling', 'standard')}; encoding: {C.get('encoding', 'one_hot').replace('_', '-')}"
    + ("; skewed numbers log-transformed" if C.get("log_skewed") else "") + (f"; {'; '.join(steps_done)}" if steps_done else "") + ".")
say(f"3. Data partition: train {len(Xtr):,} rows" + (f", validation {len(Xva):,}" if Xva is not None else "") + f", test {len(Xte):,} ({test_pct:.0%}); {split_text}, seed {seed}; "
    + f"{k}-fold " + (f"x{reps} repeated " if reps > 1 else "") + ("shuffled " if shuf else "") + "cross-validation on the training" + (" + validation" if Xva is not None else "") + " rows.")
say("4. Models considered: " + "; ".join(f"{n} CV {key} {v.mean():.3f} +/- {v.std():.3f}" for n, v in cv_all.items()) + ".")
say(f"5. Model selected: {best_name}, best {col} " + ("(lower is better)" if lower_better else "") + f"; test {key} {best_val:.3f} vs {base_val:.3f} baseline"
    + (f"; runner-up {runner[0][1]} at {runner[0][0]:.3f}" if runner else "") + ".")
say(f"6. Tuning: {tuned}.")
say(f"7. Test-set performance: {test_extra}.")
say("8. Drivers: " + (", ".join(f"'{c}'" for c in top3) if top3 else "not computed (Analyst settings)") + ".")
say("9. Limits: associations, not causes; re-check on newer data before use" + (", and classes are imbalanced." if task == "classification" and y.value_counts(normalize=True).max() > 0.7 else "."))
'''

# What an experienced analyst adds to each built-in analysis, and how to do it yourself (offline answers)
COACH = {
    "overview": (["Before any chart, confirm what one row is (a customer, an order, a campaign, a day). Half of all wrong conclusions come from mixing levels, e.g. averaging per-order values as if they were per-customer.",
                  "Note the date span and row count, and check them against what the business expects. A 'year' of data that is really 7 months will mislead every trend."],
                 ["Repeat it yourself: df.shape, df.dtypes, df.describe(), df.isna().mean(), then value_counts() on each category column.",
                  "Write down the grain (one row = ?) at the top of every analysis you share."]),
    "quality": (["Missing data is rarely random: blanks often mean 'not applicable' or a tracking gap in one channel. Ask which team owns the column before filling it.",
                 "Duplicates and impossible values (clicks > impressions, negative spend) usually point to a pipeline or join problem upstream; fix the source, not just the copy."],
                ["Repeat it yourself: df.isna().sum(), df.duplicated().sum(), and simple rule checks like (df.clicks > df.impressions).sum().",
                 "When you fill blanks, report how many and with what; stakeholders should know which numbers are estimates."]),
    "distribution": (["Marketing money (spend, revenue, order value) is almost always right-skewed: a few big values move the average. Quote the median next to the mean.",
                      "Look for spikes at round numbers or caps (0, 100, 999); they are often defaults or tracking limits, not real behaviour."],
                     ["Repeat it yourself: a histogram plus df[col].describe(percentiles=[.1,.5,.9]).",
                      "Use a log scale for money and counts when the long tail hides the bulk of the data."]),
    "correlation": (["Correlation between volumes (impressions, clicks, spend) mostly says 'bigger campaigns are bigger'. Correlate rates (CTR, CVR, ROI) to learn something about quality.",
                     "A strong correlation is a lead for a test, not proof: budget usually follows performance, so spend and revenue move together for both reasons."],
                    ["Repeat it yourself: df[num_cols].corr(method='spearman') is safer for skewed marketing data.",
                     "Before reporting a pair, plot it: one outlier can create or hide a correlation."]),
    "trend": (["Compare like with like: month vs the same month last year, or a 4-week rolling average, so seasonality and holidays don't pose as performance.",
               "Check that the mix didn't change: a rising average can come from shifting budget between channels, not from any channel improving."],
              ["Repeat it yourself: df.set_index(date).resample('W')[metric].sum(), then .rolling(4).mean().",
               "Annotate launches, price changes and tracking changes on the chart; they explain most breaks."]),
    "compare": (["Pool rates (total conversions ÷ total contacts) instead of averaging each group's rate; averages of rates over-weight small groups.",
                 "A gap matters when it beats the noise: check the group sizes and whether the 95% ranges overlap before ranking."],
                ["Repeat it yourself: df.groupby(group).agg(n=('id','size'), conv=('converted','sum')) and divide conv by n.",
                 "Report n next to every rate so readers can judge it themselves."]),
    "model": (["A model is only useful if it beats the simple baseline by enough to change a decision; check the margin in the Model report, not just the score.",
               "Top drivers are associations. Before acting, ask whether each driver is something marketing controls (channel, offer, timing) or just describes the customer."],
              ["Repeat it yourself: split train/test, compare a baseline with 2-3 models using cross-validation, then read permutation importance.",
               "Score a fresh month the model never saw before trusting it in a campaign."]),
}

RECIPES = {
    "overview": ("Overview", OVERVIEW),
    "quality": ("Data quality check", QUALITY),
    "distribution": ("Distributions", DISTRIBUTION),
    "correlation": ("Correlations", CORRELATION),
    "trend": ("Trend over time", TREND),
    "compare": ("Group comparison", COMPARE),
    "model": ("Predictive model", MODEL),
}

# ---------------------------------------------------------------------------
# Routing
# ---------------------------------------------------------------------------
def _norm(s: str) -> str:
    return re.sub(r"[\s_]+", " ", s.lower()).strip()


def mentioned_columns(text: str, profile: dict) -> list[tuple[int, str]]:
    """Columns named in the question, as (position, name) in order of appearance."""
    low = _norm(text)
    found: list[tuple[int, str]] = []
    for c in profile["columns"]:
        form = _norm(c["name"])
        if not form:
            continue
        m = re.search(r"(?<![a-z0-9])" + re.escape(form) + r"(?![a-z0-9])", low)
        if m:
            found.append((m.start(), c["name"]))
    return sorted(found)


def _mask_columns(text: str, profile: dict) -> str:
    """Normalized text with column names blanked out (same length, so positions still align).

    Keeps a column such as `monthly_charges` from being read as the intent word "monthly".
    """
    low = _norm(text)
    for c in sorted(profile["columns"], key=lambda c: -len(c["name"])):
        form = _norm(c["name"])
        if form:
            low = re.sub(
                r"(?<![a-z0-9])" + re.escape(form) + r"(?![a-z0-9])",
                lambda m: " " * len(m.group()),
                low,
            )
    return low


def _kind(profile: dict, name: str) -> str:
    return next(c["kind"] for c in profile["columns"] if c["name"] == name)


def _usable_target(profile: dict, name: str) -> bool:
    col = next(c for c in profile["columns"] if c["name"] == name)
    if col["unique"] < 2:
        return False
    return col["kind"] in ("numeric", "boolean") or (
        col["kind"] == "categorical" and col["unique"] <= 20
    )


def route(text: str, profile: dict) -> tuple[str, dict, bool]:
    """Pick a recipe. Returns (recipe_key, params, matched_a_keyword)."""
    t = _mask_columns(text, profile)  # intent keywords only, column names removed
    cols = mentioned_columns(text, profile)
    names = [n for _, n in cols]
    by_kind = lambda *kinds: [c["name"] for c in profile["columns"] if c["kind"] in kinds]  # noqa: E731
    P = {
        "dataset": profile["name"],
        "numeric": by_kind("numeric"),
        "categorical": by_kind("categorical"),
        "boolean": by_kind("boolean"),
        "datetime": by_kind("datetime"),
        "ids": by_kind("id"),
        "focus": names,
        "rank": "spearman" in t or "rank corr" in t,
        "target": None,
    }
    cat_like = lambda n: _kind(profile, n) in ("categorical", "boolean")  # noqa: E731
    matched = True

    verb = re.search(r"\b(predict\w*|forecast\w*|classif\w*|estimat\w*|regress\w*)\b", t)
    if verb or re.search(r"\b(model|machine learning|random forest|train|feature importance)\b", t):
        after = [n for pos, n in cols if verb is None or pos >= verb.start()]
        target = next((n for n in after + names if _usable_target(profile, n)), None)
        target = target or guess_target(profile)
        if target:
            P["target"], P["task"] = target, task_type(profile, target)
            return "model", P, True

    if re.search(r"correlat|relationship between|heat ?map|associat", t):
        P["target"] = names[0] if names else None
        return "correlation", P, True

    if re.search(r"missing|\bnulls?\b|\bnan\b|data quality|clean|duplicate|outlier", t):
        return "quality", P, True

    if P["datetime"] and re.search(
        r"trend|over time|time series|monthly|weekly|daily|yearly|seasonal|by (month|week|day|year)", t
    ):
        date = next((n for n in names if n in P["datetime"]), P["datetime"][0])
        measure = next((n for n in names if n in P["numeric"]), None) or (
            P["numeric"][0] if P["numeric"] else None
        )
        group = next((n for n in names if cat_like(n) and next(
            c for c in profile["columns"] if c["name"] == n)["unique"] <= 8), None)
        agg = "sum" if re.search(r"total|sum|revenue|sales|count|volume|units", t) else "mean"
        P.update(date=date, measure=measure, group=group, agg=agg)
        return "trend", P, True

    if re.search(r"distribution|histogram|spread|skew|box ?plot|range of", t):
        return "distribution", P, True

    group = next((n for n in names if cat_like(n) and next(
        c for c in profile["columns"] if c["name"] == n)["unique"] <= 30), None)
    if group and re.search(r"\b(by|across|between|compare|comparison|versus|vs|per|differ\w*|each)\b", t):
        measure = next((n for n in names if n != group and _kind(profile, n) in ("numeric", "boolean", "categorical")), None)
        if measure is None:
            tgt = guess_target(profile)
            measure = tgt if tgt and tgt != group else (P["numeric"][0] if P["numeric"] else None)
        if measure:
            P.update(group=group, measure=measure)
            return "compare", P, True

    matched = bool(re.search(r"overview|summar|describe|explor|eda|analy[sz]e|insight|interesting|profile|look at", t))
    return "overview", P, matched


def _pick_dataset(session: Session, text: str) -> dict:
    low = text.lower()
    for d in session.datasets:
        if d["name"] in low or d["filename"].lower() in low:
            return d
    return session.datasets[-1]


# ---------------------------------------------------------------------------
# Turn runner (same event protocol as the LLM agent)
# ---------------------------------------------------------------------------
def run_turn(session: Session, text: str) -> Iterator[dict]:
    if not session.datasets:
        yield {
            "type": "text",
            "text": "Upload a dataset first (CSV, Excel, JSON or Parquet), then ask a question about it.",
        }
        return
    record = _pick_dataset(session, text)
    profile = record["profile"]
    key, params, matched = route(text, profile)
    title, body = RECIPES[key]
    yield {"type": "status", "text": f"Running: {title.lower()}…"}

    from . import analyst
    params = {**params, "cfg": analyst.load(), "cleaning": record.get("cleaning") or []}   # Analyst settings shape every built-in analysis
    code = "P = " + repr(params) + "\n" + COMMON + body
    res = session.worker.run(code)
    insights = [ln[len("INSIGHT: "):] for ln in res.get("stdout", "").splitlines() if ln.startswith("INSIGHT: ")]
    res["stdout"] = "\n".join(ln for ln in res.get("stdout", "").splitlines() if not ln.startswith("INSIGHT: "))
    events, _ = result_events(session, res, code, session.figure_count())
    yield from events

    if not res.get("ok"):
        yield {
            "type": "text",
            "text": f"The built-in **{title.lower()}** analysis failed on `{profile['name']}`. "
            "The error is in the step details above.",
        }
        return
    lines = [f"**{title}** for `{profile['name']}`", ""]
    lines += [f"- {s}" for s in insights]
    read, skill = COACH.get(key, ([], []))
    if read:
        lines += ["", "### The senior analyst's read"] + [f"- {t}" for t in read]
    if skill:
        lines += ["", "### Build the skill"] + [f"- {t}" for t in skill]
    if not matched:
        lines += [
            "",
            "_I ran a general overview because I could not map your question to a built-in analysis. "
            "Offline mode understands: overview, data quality, distributions, correlations, trends, "
            "group comparisons and predictions (for example, “predict churn”). Set `ANTHROPIC_API_KEY` "
            "to ask free-form questions._",
        ]
    yield {"type": "text", "text": "\n".join(lines)}
