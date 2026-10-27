"""Analyst settings: how analyses, charts and models are run. One saved set, shared by every chat.

SCHEMA drives the settings page (the front end builds its form from it), validation, the AI's
instructions (to_prompt) and the built-in offline analyses (fallback.MODEL reads P["cfg"]).
"""
from __future__ import annotations

import json
from pathlib import Path

from . import config

MODELS_CLF = ["baseline", "logistic", "decision_tree", "random_forest", "gradient_boosting", "knn", "naive_bayes", "svm"]
MODELS_REG = ["baseline", "linear", "ridge", "lasso", "decision_tree", "random_forest", "gradient_boosting", "knn", "svm"]

SCHEMA = [
    {"group": "General", "fields": [
        {"key": "random_state", "label": "Random seed", "type": "int", "default": 42, "min": 0, "max": 99999,
         "help": "Same seed = same split and same results every run."},
        {"key": "sample_rows_max", "label": "Max rows used for heavy work", "type": "int", "default": 50000, "min": 1000, "max": 2000000,
         "help": "Larger files are randomly sampled to this size for modeling and slow charts."},
        {"key": "decimals", "label": "Decimals in results", "type": "int", "default": 3, "min": 0, "max": 6},
        {"key": "show_code", "label": "Show the Python code in answers", "type": "bool", "default": False},
    ]},
    {"group": "Data preparation", "fields": [
        {"key": "exclude_columns", "label": "Always exclude these columns", "type": "text", "default": "",
         "help": "Comma-separated column names never used as inputs (IDs are excluded automatically)."},
        {"key": "missing_numeric", "label": "Missing numbers", "type": "select", "default": "median",
         "options": ["median", "mean", "zero", "drop_rows", "median_plus_indicator"],
         "help": "median_plus_indicator also adds a yes/no 'was missing' column."},
        {"key": "missing_categorical", "label": "Missing categories", "type": "select", "default": "most_frequent",
         "options": ["most_frequent", "missing_category", "drop_rows"]},
        {"key": "drop_column_missing_pct", "label": "Drop a column when more than this % is missing", "type": "int",
         "default": 60, "min": 0, "max": 100},
        {"key": "outliers", "label": "Outliers in numbers", "type": "select", "default": "keep",
         "options": ["keep", "clip_iqr", "clip_1_99_pct", "remove_iqr"]},
        {"key": "scaling", "label": "Scale numbers", "type": "select", "default": "standard", "options": ["standard", "minmax", "robust", "none"]},
        {"key": "log_skewed", "label": "Log-transform strongly skewed numbers", "type": "bool", "default": False},
        {"key": "encoding", "label": "Encode categories", "type": "select", "default": "one_hot", "options": ["one_hot", "ordinal"]},
        {"key": "max_categories", "label": "Max categories per column", "type": "int", "default": 50, "min": 2, "max": 500,
         "help": "Columns with more distinct values are left out of models."},
        {"key": "rare_category_pct", "label": "Group categories rarer than this % into 'Other'", "type": "float",
         "default": 0.0, "min": 0, "max": 20},
        {"key": "drop_duplicates", "label": "Drop duplicate rows first", "type": "bool", "default": False},
    ]},
    {"group": "Data partition", "fields": [
        {"key": "test_pct", "label": "Test set %", "type": "int", "default": 20, "min": 5, "max": 50},
        {"key": "validation_pct", "label": "Validation set % (0 = none)", "type": "int", "default": 0, "min": 0, "max": 40,
         "help": "Taken from the training part; used to compare models before the final test."},
        {"key": "split_method", "label": "How to split", "type": "select", "default": "stratified",
         "options": ["stratified", "random", "time_based"], "help": "time_based trains on older rows and tests on the newest."},
        {"key": "cv_folds", "label": "Cross-validation folds (k)", "type": "int", "default": 5, "min": 2, "max": 20},
        {"key": "cv_repeats", "label": "Cross-validation repeats", "type": "int", "default": 1, "min": 1, "max": 10},
        {"key": "cv_shuffle", "label": "Shuffle before making folds", "type": "bool", "default": True},
    ]},
    {"group": "Predictive modeling", "fields": [
        {"key": "task", "label": "Task type", "type": "select", "default": "auto", "options": ["auto", "classification", "regression"]},
        {"key": "models_classification", "label": "Candidate models (classification)", "type": "multi", "default": ["baseline", "logistic", "gradient_boosting"],
         "options": MODELS_CLF},
        {"key": "models_regression", "label": "Candidate models (regression)", "type": "multi", "default": ["baseline", "ridge", "gradient_boosting"],
         "options": MODELS_REG},
        {"key": "metric_classification", "label": "Metric that picks the winner (classification)", "type": "select", "default": "auto",
         "options": ["auto", "roc_auc", "f1", "accuracy", "balanced_accuracy", "precision", "recall", "average_precision"],
         "help": "auto = ROC AUC for yes/no, F1 for more classes."},
        {"key": "metric_regression", "label": "Metric that picks the winner (regression)", "type": "select", "default": "r2",
         "options": ["r2", "rmse", "mae"]},
        {"key": "select_on", "label": "Choose the winner on", "type": "select", "default": "cross_validation",
         "options": ["cross_validation", "validation_set", "test_set"]},
        {"key": "imbalance", "label": "Class imbalance", "type": "select", "default": "none",
         "options": ["none", "class_weight_balanced", "undersample_majority", "oversample_minority"]},
        {"key": "threshold", "label": "Yes/no decision threshold", "type": "float", "default": 0.5, "min": 0.01, "max": 0.99},
        {"key": "optimise_threshold", "label": "Pick the threshold that maximises F1 instead", "type": "bool", "default": False},
        {"key": "tuning", "label": "Hyperparameter tuning", "type": "select", "default": "none", "options": ["none", "random_search", "grid_search"]},
        {"key": "tuning_iterations", "label": "Tuning tries (random search)", "type": "int", "default": 20, "min": 5, "max": 200},
        {"key": "importance", "label": "Feature importance", "type": "select", "default": "permutation",
         "options": ["permutation", "model_based", "none"]},
        {"key": "importance_repeats", "label": "Permutation repeats", "type": "int", "default": 5, "min": 1, "max": 50},
        {"key": "top_features", "label": "Features shown in importance chart", "type": "int", "default": 10, "min": 3, "max": 40},
    ]},
    {"group": "Exploratory analysis", "fields": [
        {"key": "correlation", "label": "Correlation method", "type": "select", "default": "pearson", "options": ["pearson", "spearman", "kendall"]},
        {"key": "alpha", "label": "Significance level (alpha)", "type": "float", "default": 0.05, "min": 0.001, "max": 0.2},
        {"key": "multiple_testing", "label": "Multiple-testing correction", "type": "select", "default": "none",
         "options": ["none", "bonferroni", "fdr_bh"]},
        {"key": "top_pairs", "label": "Strongest pairs to list", "type": "int", "default": 5, "min": 1, "max": 30},
        {"key": "check_normality", "label": "Check normality before tests", "type": "bool", "default": False},
        {"key": "effect_sizes", "label": "Always report effect sizes", "type": "bool", "default": True},
    ]},
    {"group": "Clustering & segmentation", "fields": [
        {"key": "cluster_method", "label": "Method", "type": "select", "default": "kmeans", "options": ["kmeans", "agglomerative", "gaussian_mixture", "dbscan"]},
        {"key": "k_min", "label": "Smallest number of clusters", "type": "int", "default": 2, "min": 2, "max": 20},
        {"key": "k_max", "label": "Largest number of clusters", "type": "int", "default": 8, "min": 2, "max": 30},
        {"key": "k_choice", "label": "Choose the number of clusters by", "type": "select", "default": "silhouette",
         "options": ["silhouette", "elbow", "davies_bouldin", "bic"]},
    ]},
    {"group": "Time series", "fields": [
        {"key": "resample", "label": "Time grouping", "type": "select", "default": "auto", "options": ["auto", "day", "week", "month", "quarter", "year"]},
        {"key": "forecast_horizon", "label": "Forecast periods ahead", "type": "int", "default": 3, "min": 1, "max": 60},
        {"key": "forecast_method", "label": "Forecast method", "type": "select", "default": "auto",
         "options": ["auto", "naive", "moving_average", "exponential_smoothing", "arima", "regression_with_trend"]},
        {"key": "rolling_window", "label": "Rolling average window (periods)", "type": "int", "default": 3, "min": 1, "max": 52},
    ]},
    {"group": "Visualization", "fields": [
        {"key": "chart_max_categories", "label": "Max colored categories per chart", "type": "int", "default": 8, "min": 2, "max": 8,
         "help": "The rest fold into 'Other'."},
        {"key": "hist_bins", "label": "Histogram bins (0 = automatic)", "type": "int", "default": 0, "min": 0, "max": 200},
        {"key": "sort_bars", "label": "Sort bars by value", "type": "bool", "default": True},
        {"key": "label_bars", "label": "Write values on bars", "type": "bool", "default": False},
        {"key": "annotate_heatmaps", "label": "Write values in heatmaps", "type": "bool", "default": True},
        {"key": "chart_size", "label": "Chart size", "type": "select", "default": "standard", "options": ["compact", "standard", "wide"]},
        {"key": "max_charts", "label": "Max charts per answer", "type": "int", "default": 3, "min": 1, "max": 10},
        {"key": "preferred_charts", "label": "Preferred chart types", "type": "text", "default": "",
         "help": "Optional, e.g. 'box plots over histograms, no stacked bars'."},
    ]},
]

FIELDS = {f["key"]: f for g in SCHEMA for f in g["fields"]}


def defaults() -> dict:
    return {k: (list(f["default"]) if isinstance(f["default"], list) else f["default"]) for k, f in FIELDS.items()}


def _path() -> Path:
    d = config.WORKSPACE
    d.mkdir(parents=True, exist_ok=True)
    return d / "analyst_settings.json"


def validate(values: dict) -> dict:
    """Clean user input: unknown keys dropped, numbers clamped, choices checked. Never raises."""
    out = defaults()
    if not isinstance(values, dict):
        return out
    for k, v in values.items():
        f = FIELDS.get(k)
        if not f:
            continue
        try:
            if f["type"] in ("int", "float"):
                x = int(float(v)) if f["type"] == "int" else float(v)
                out[k] = min(max(x, f.get("min", x)), f.get("max", x))
            elif f["type"] == "bool":
                out[k] = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes", "on")
            elif f["type"] == "select":
                if v in f["options"]:
                    out[k] = v
            elif f["type"] == "multi":
                picked = [x for x in (v or []) if x in f["options"]]
                if picked:
                    out[k] = picked
            else:
                out[k] = str(v)[:500]
        except (TypeError, ValueError, OverflowError):
            pass
    if out["k_max"] < out["k_min"]:
        out["k_max"] = out["k_min"]
    if out["test_pct"] + out["validation_pct"] > 80:
        out["validation_pct"] = 80 - out["test_pct"]
    return out


def load() -> dict:
    try:
        return validate(json.loads(_path().read_text()))
    except (OSError, ValueError):
        return defaults()


def save(values: dict) -> dict:
    clean = validate(values)
    _path().write_text(json.dumps(clean, indent=2))
    return clean


def changed(values: dict) -> dict:
    d = defaults()
    return {k: v for k, v in values.items() if v != d.get(k)}


def to_prompt(values: dict) -> str:
    """Instructions for the AI: follow every setting; say so in Technical details."""
    custom = changed(values)
    base = ("# Analyst settings\nDefaults: seed 42, stratified 80/20 train/test split, 5-fold shuffled cross-validation, "
            "median / most-frequent imputation, standard scaling, one-hot encoding, baseline + logistic/ridge + gradient "
            "boosting, ROC AUC (yes/no) or R2 to pick the winner, permutation importance, Pearson correlation, alpha 0.05, "
            "k-means with 2-8 clusters by silhouette, at most 8 colored categories and 3 charts per answer.")
    if not custom:
        return base
    lines = [f"- {FIELDS[k]['label']}: {', '.join(v) if isinstance(v, list) else v}" for k, v in custom.items()]
    return (base + "\nThe team's analyst changed these; follow them exactly in code unless the user's message asks "
            "otherwise, and say in Technical details which ones you applied:\n" + "\n".join(lines))
