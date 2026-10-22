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

def say(s):
    print("INSIGHT: " + s)

def title_fig(fig, text):
    fig.suptitle(text, x=0.01, ha="left", fontweight="semibold")

def heatmap(corr, title):
    n = len(corr)
    size = min(10, max(4.5, 0.55 * n + 2))
    fig, ax = plt.subplots(figsize=(size, size * 0.85))
    sns.heatmap(corr, cmap="ds_div", vmin=-1, vmax=1, center=0, annot=n <= 12, fmt=".2f",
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
        sns.histplot(df[c].dropna(), bins=30, ax=ax, color=PALETTE[0])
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
        vc = df[c].astype(str).value_counts().head(8).sort_values()
        ax.barh(vc.index, vc.values, color=PALETTE[0])
        ax.set_title(c)
        ax.grid(axis="x")
        ax.grid(axis="y", visible=False)
    fig.tight_layout()
if dts:
    d = df[dts[0]].dropna()
    say(f"'{dts[0]}' spans {d.min():%Y-%m-%d} to {d.max():%Y-%m-%d}.")
if len(num) >= 3:
    corr = df[num].corr()
    heatmap(corr, "Correlation between numeric columns")
    pairs = top_pairs(corr)
    if len(pairs) and abs(pairs.iloc[0]) >= 0.5:
        (a, b), r = pairs.index[0], pairs.iloc[0]
        say(f"Strongest linear relationship: '{a}' and '{b}' (r = {r:.2f}).")
'''

QUALITY = '''
n = len(df)
miss = df.isna().sum()
miss = miss[miss > 0].sort_values(ascending=False)
if len(miss):
    tbl = pd.DataFrame({"column": miss.index, "missing": miss.values, "percent": (100 * miss.values / n).round(2)})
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
        sns.histplot(s, bins=30, kde=True, ax=a1, color=PALETTE[0])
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
    method = "spearman" if P.get("rank") else "pearson"
    corr = df[num].corr(method=method)
    heatmap(corr, f"{method.title()} correlation")
    pairs = top_pairs(corr)
    tbl = pd.DataFrame({"variable 1": [a for a, b in pairs.index[:10]], "variable 2": [b for a, b in pairs.index[:10]], "r": pairs.values[:10].round(3)})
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
    keep = d[group].astype(str).value_counts().head(8).index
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
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import (accuracy_score, confusion_matrix, f1_score, mean_absolute_error,
                             mean_squared_error, r2_score, roc_auc_score, roc_curve)
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

target, task = P["target"], P["task"]
data = df.dropna(subset=[target]).copy()
if len(data) > 50000:
    data = data.sample(50000, random_state=42)
    say("Used a random sample of 50,000 rows to keep training fast.")
feat_num = [c for c in P["numeric"] if c != target]
feat_cat = [c for c in P["categorical"] + P["boolean"] if c != target and df[c].nunique() <= 50]
for c in feat_cat:
    data[c] = data[c].astype(str)
X = data[feat_num + feat_cat]
y = data[target].astype(str) if task == "classification" else data[target].astype(float)
if X.shape[1] == 0:
    raise ValueError("No usable feature columns for modeling.")

pre = ColumnTransformer([
    ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), feat_num),
    ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")), ("oh", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), feat_cat),
])
if task == "classification":
    classes = sorted(y.unique())
    pos = next((c for c in classes if c.lower() in ("yes", "true", "1", "y", "positive")), classes[-1])
    binary = len(classes) == 2
    models = {
        "Baseline (most common class)": DummyClassifier(strategy="prior"),
        "Logistic regression": LogisticRegression(max_iter=1000),
        "Gradient boosting": HistGradientBoostingClassifier(random_state=42),
    }
else:
    models = {
        "Baseline (predict the mean)": DummyRegressor(),
        "Ridge regression": Ridge(alpha=1.0),
        "Gradient boosting": HistGradientBoostingRegressor(random_state=42),
    }
try:
    strat = y if task == "classification" else None
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42, stratify=strat)
except ValueError:
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42)

rows, fitted = [], {}
for name, est in models.items():
    pipe = Pipeline([("pre", pre), ("model", est)]).fit(Xtr, ytr)
    pred = pipe.predict(Xte)
    fitted[name] = pipe
    if task == "classification":
        row = {"model": name, "accuracy": accuracy_score(yte, pred), "F1 (macro)": f1_score(yte, pred, average="macro")}
        if binary:
            row["ROC AUC"] = roc_auc_score((yte == pos).astype(int), pipe.predict_proba(Xte)[:, list(pipe.classes_).index(pos)])
        rows.append(row)
    else:
        rows.append({"model": name, "R2": r2_score(yte, pred), "RMSE": mean_squared_error(yte, pred) ** 0.5, "MAE": mean_absolute_error(yte, pred)})
res = pd.DataFrame(rows).round(3)
key = ("ROC AUC" if binary else "F1 (macro)") if task == "classification" else "R2"
best_name = res.iloc[1:].sort_values(key, ascending=False).iloc[0]["model"]
best = fitted[best_name]
show_table(res, title=f"Held-out performance (20% test set, n = {len(yte)})")

scoring = ("roc_auc" if binary else "f1_macro") if task == "classification" else "r2"
cv_y = (y == pos).astype(int) if task == "classification" and binary else y
# Shuffle the folds: files are often sorted by date or by outcome, and unshuffled folds then test on a
# different period than they train on (this made the CV score read as chance level on time-ordered data).
folds = (StratifiedKFold if task == "classification" else KFold)(n_splits=5, shuffle=True, random_state=42)
cv = cross_val_score(Pipeline([("pre", pre), ("model", models[best_name])]), X, cv_y, cv=folds, scoring=scoring)
base_val = res.iloc[0][key]
best_val = res.set_index("model").loc[best_name, key]
what = "target" if task == "regression" else "outcome"
say(f"{best_name} is the best model for predicting '{target}': {key} = {best_val:.3f} on held-out data versus {base_val:.3f} for the baseline.")
say(f"5-fold cross-validation {key}: {cv.mean():.3f} +/- {cv.std():.3f}.")

fig, axes = plt.subplots(1, 2, figsize=(10, 4))
pred = best.predict(Xte)
if task == "classification":
    cm = confusion_matrix(yte, pred, labels=classes)
    sns.heatmap(cm, annot=True, fmt="d", cmap="ds_seq", cbar=False, xticklabels=classes, yticklabels=classes, ax=axes[0], linewidths=1, linecolor="#fcfcfb")
    axes[0].set_title("Confusion matrix (test set)")
    axes[0].set_xlabel("Predicted")
    axes[0].set_ylabel("Actual")
    axes[0].grid(False)
    if binary:
        proba = best.predict_proba(Xte)[:, list(best.classes_).index(pos)]
        fpr, tpr, _ = roc_curve((yte == pos).astype(int), proba)
        axes[1].plot(fpr, tpr, color=PALETTE[0])
        axes[1].plot([0, 1], [0, 1], color="#c3c2b7", linestyle="--")
        axes[1].set_title(f"ROC curve (AUC {roc_auc_score((yte == pos).astype(int), proba):.2f})")
        axes[1].set_xlabel("False positive rate")
        axes[1].set_ylabel("True positive rate")
        axes[1].grid(True)
    else:
        axes[1].set_visible(False)
    shares = y.value_counts(normalize=True)
    say(f"Class balance: " + ", ".join(f"{k} {v:.0%}" for k, v in shares.items()) + (". Accuracy alone can mislead when classes are imbalanced." if shares.max() > 0.7 else "."))
else:
    axes[0].scatter(yte, pred, s=12, alpha=0.5, color=PALETTE[0])
    lims = [min(yte.min(), pred.min()), max(yte.max(), pred.max())]
    axes[0].plot(lims, lims, color="#c3c2b7", linestyle="--")
    axes[0].set_title("Predicted vs actual (test set)")
    axes[0].set_xlabel("Actual")
    axes[0].set_ylabel("Predicted")
    axes[0].grid(True)
    axes[1].hist(yte - pred, bins=30, color=PALETTE[0])
    axes[1].set_title("Residuals")
fig.tight_layout()

Xs = Xte.sample(min(len(Xte), 2000), random_state=42)
ys = yte.loc[Xs.index]
pi = permutation_importance(best, Xs, ys, n_repeats=5, random_state=42, n_jobs=1)
imp = pd.Series(pi.importances_mean, index=X.columns).sort_values().tail(10)
fig, ax = plt.subplots(figsize=(7, max(2.6, 0.38 * len(imp) + 1.2)))
ax.barh(imp.index, imp.values, color=PALETTE[0])
ax.set_title("Most important features (permutation importance)")
ax.grid(axis="x")
ax.grid(axis="y", visible=False)
fig.tight_layout()
top3 = imp.sort_values(ascending=False).head(3).index.tolist()
say("Most influential features: " + ", ".join(f"'{c}'" for c in top3) + ".")
say("Check that none of the top features is derived from the target, which would be data leakage. Importance shows predictive value, not cause.")

# Model report: every step an analyst needs to check or repeat the model
cv_all = {n: cross_val_score(Pipeline([("pre", pre), ("model", m)]), X, cv_y, cv=folds, scoring=scoring) for n, m in models.items()}
show_table(pd.DataFrame([{"model": n, f"CV {key} (mean)": round(v.mean(), 3), "CV spread (std)": round(v.std(), 3),
                          f"Test {key}": res.set_index("model").loc[n, key]} for n, v in cv_all.items()]),
           title="Models considered (5-fold cross-validation and held-out test)")
dropped = [c for c in df.columns if c not in feat_num + feat_cat + [target]]
runner = sorted(((v.mean(), n) for n, v in cv_all.items() if n != best_name and not n.startswith("Baseline")), reverse=True)
say("**Model report** (every step, so an analyst can check or repeat it):")
say(f"1. Goal and target: predict '{target}' ({task}" + (f", positive class '{pos}'" if task == "classification" else "") + ").")
say(f"2. Data preparation: {len(data):,} rows ({len(df) - len(data):,} dropped: missing target or sampling); {len(feat_num)} numeric and {len(feat_cat)} category features. "
    f"Excluded: {', '.join(dropped[:12]) or 'none'} (IDs, free text, too many categories or leakage). Missing numbers -> median, missing categories -> most common; numbers scaled, categories one-hot encoded.")
say(f"3. Data partition: train {len(Xtr):,} rows (80%), test {len(Xte):,} rows (20%), " + ("stratified by the outcome, " if task == "classification" else "random, ")
    + "random_state 42; every candidate is also scored by 5-fold " + ("stratified " if task == "classification" else "") + "shuffled cross-validation on all rows.")
say("4. Models considered: " + "; ".join(f"{n} CV {key} {v.mean():.3f} +/- {v.std():.3f}" for n, v in cv_all.items()) + ".")
cv_best = max((n for n in cv_all if not n.startswith("Baseline")), key=lambda n: cv_all[n].mean())
say(f"5. Model selected: {best_name}, highest {key} on the test set ({best_val:.3f} vs {base_val:.3f} baseline; CV {cv_all[best_name].mean():.3f})"
    + ("; cross-validation agrees" if cv_best == best_name else f"; note cross-validation slightly prefers {cv_best}, so the two are close")
    + (f"; runner-up {runner[0][1]} at CV {runner[0][0]:.3f}" if runner and runner[0][1] != cv_best else "") + ". Simpler models win ties because they are easier to explain.")
say("6. Tuning: library defaults (no hyperparameter search); a search could add a little accuracy.")
say(f"7. Test-set performance: {key} {best_val:.3f}" + (" with a 50% probability threshold; see the confusion matrix." if task == "classification" else "; see predicted vs actual."))
say("8. Drivers: " + ", ".join(f"'{c}'" for c in top3) + " (permutation importance on the test set).")
say("9. Limits: associations, not causes; re-check on newer data before use" + (", and classes are imbalanced." if task == "classification" and y.value_counts(normalize=True).max() > 0.7 else "."))
'''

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
    if not matched:
        lines += [
            "",
            "_I ran a general overview because I could not map your question to a built-in analysis. "
            "Offline mode understands: overview, data quality, distributions, correlations, trends, "
            "group comparisons and predictions (for example, “predict churn”). Set `ANTHROPIC_API_KEY` "
            "to ask free-form questions._",
        ]
    yield {"type": "text", "text": "\n".join(lines)}
