"""Every built-in recipe must run cleanly on realistic data and produce figures + insights."""
import pytest
from conftest import SAMPLES

from app import fallback
from app.profiler import profile_dataframe

CASES = [
    ("telco_churn.csv", "give me an overview of this data", "overview"),
    ("telco_churn.csv", "check data quality and missing values", "quality"),
    ("telco_churn.csv", "show the distribution of monthly_charges", "distribution"),
    ("telco_churn.csv", "which variables are correlated?", "correlation"),
    ("telco_churn.csv", "predict churn from the other columns", "model"),
    ("telco_churn.csv", "compare monthly charges by contract", "compare"),
    ("telco_churn.csv", "how does churn differ by contract?", "compare"),
    ("retail_sales.csv", "show the revenue trend over time by region", "trend"),
    ("retail_sales.csv", "predict revenue", "model"),
    ("retail_sales.csv", "total revenue by category", "compare"),
]


@pytest.mark.parametrize("file,question,expected", CASES)
def test_recipe_runs(make_session, file, question, expected):
    session = make_session()
    session.ingest(SAMPLES / file)
    key, _, _ = fallback.route(question, session.datasets[-1]["profile"])
    assert key == expected

    events = list(fallback.run_turn(session, question))
    steps = [e for e in events if e["type"] == "step"]
    assert steps and steps[0]["ok"], steps[0].get("error") if steps else events
    assert any(e["type"] == "figure" for e in events), "recipe should draw at least one chart"
    text = next(e for e in events if e["type"] == "text")["text"]
    assert text.count("\n- ") >= 2, text  # at least two insight bullets


def test_target_is_taken_from_the_question(make_session):
    session = make_session()
    session.ingest(SAMPLES / "retail_sales.csv")
    _, params, _ = fallback.route("predict units from price and region", session.datasets[-1]["profile"])
    assert params["target"] == "units" and params["task"] == "regression"


def test_no_dataset_gives_guidance(make_session):
    events = list(fallback.run_turn(make_session(), "hello"))
    assert "Upload a dataset" in events[0]["text"]


def test_profile_handles_messy_columns():
    import numpy as np
    import pandas as pd

    df = pd.DataFrame({"a": [1, 2, None] * 10, "b": ["x", "y", "z"] * 10, "c": [None] * 30})
    p = profile_dataframe(df, "t")
    kinds = {c["name"]: c["kind"] for c in p["columns"]}
    assert kinds == {"a": "numeric", "b": "categorical", "c": "empty"}
    assert p["missing_cells"] == 40 and np.isfinite(p["memory_mb"])


def test_target_guess_prefers_the_real_outcome_column():
    import numpy as np
    import pandas as pd

    from app.profiler import guess_target, profile_dataframe

    rng = np.random.default_rng(0)
    n = 300
    bank = pd.DataFrame({
        "age": rng.integers(18, 90, n), "default": rng.choice(["no", "yes"], n, p=[0.98, 0.02]),
        "poutcome": rng.choice(["unknown", "failure", "success", "other"], n),
        "y": rng.choice(["no", "yes"], n, p=[0.88, 0.12]),
    })
    assert guess_target(profile_dataframe(bank, "bank")) == "y"
    telco = pd.DataFrame({"tenure": rng.integers(1, 70, n), "churn": rng.choice(["Yes", "No"], n),
                          "price": rng.normal(50, 5, n)})
    assert guess_target(profile_dataframe(telco, "telco")) == "churn"
    sales = pd.DataFrame({"units": rng.integers(1, 9, n), "revenue": rng.normal(100, 9, n)})
    assert guess_target(profile_dataframe(sales, "sales")) == "revenue"


def test_cross_validation_is_not_fooled_by_time_ordered_files(make_session):
    """Sorted-by-outcome data used to give chance-level CV next to a good held-out score."""
    import re

    import numpy as np
    import pandas as pd

    from app import fallback

    rng = np.random.default_rng(1)
    n = 1500
    x = rng.normal(size=n)
    y = (x + rng.normal(scale=0.7, size=n) > 0.8).astype(int)
    df = pd.DataFrame({"signal": x, "noise": rng.normal(size=n), "y": np.where(y, "yes", "no")})
    df = df.sort_values("y").reset_index(drop=True)          # worst case: all "no" first, all "yes" last
    s = make_session()
    path = s.dir / "uploads" / "ordered.csv"
    df.to_csv(path, index=False)
    s.ingest(path)
    text = "\n".join(e["text"] for e in fallback.run_turn(s, "predict y") if e["type"] == "text")
    held = float(re.search(r"test ROC AUC = (\d\.\d+)", text).group(1))
    cv = float(re.search(r"cross-validation ROC AUC: (\d\.\d+)", text).group(1))
    assert held > 0.8 and abs(held - cv) < 0.1, text


@pytest.mark.parametrize("file,question", [("telco_churn.csv", "predict churn from the other columns"), ("retail_sales.csv", "predict revenue")])
def test_model_recipe_reports_every_modeling_step(make_session, file, question):
    session = make_session()
    session.ingest(SAMPLES / file)
    text = "\n".join(e["text"] for e in fallback.run_turn(session, question) if e["type"] == "text")
    for part in ("Goal and target", "Data preparation", "Data partition", "Models considered", "Model selected",
                 "Tuning", "Test-set performance", "Drivers", "Limits"):
        assert part in text, part
    assert "train" in text and "test" in text and "Baseline" in text


def test_analyst_settings_change_the_built_in_model(make_session, monkeypatch, tmp_path):
    from app import analyst, config
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    analyst.save({"test_pct": 30, "validation_pct": 10, "cv_folds": 3, "missing_numeric": "median_plus_indicator",
                  "models_classification": ["logistic", "random_forest", "decision_tree"], "metric_classification": "f1",
                  "tuning": "grid_search", "scaling": "robust"})
    session = make_session()
    session.ingest(SAMPLES / "telco_churn.csv")
    text = "\n".join(e["text"] for e in fallback.run_turn(session, "predict churn from the other columns") if e["type"] == "text")
    assert "3-fold" in text and "validation 20" in text and "test 600 (30%)" in text
    assert "Random forest" in text and "Decision tree" in text and "Baseline" in text
    assert "test F1" in text and "grid search" in text and "scaling: robust" in text and "median plus indicator" in text


def test_analyst_settings_validate_and_feed_the_ai(monkeypatch, tmp_path):
    from app import analyst, config
    from app.prompts import build_system_prompt
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    v = analyst.save({"cv_folds": 99, "test_pct": "25", "task": "nonsense", "k_min": 6, "k_max": 3, "unknown": 1})
    assert v["cv_folds"] == 20 and v["test_pct"] == 25 and v["task"] == "auto" and v["k_max"] == 6 and "unknown" not in v
    prompt = build_system_prompt([])
    assert "# Analyst settings" in prompt and "Cross-validation folds (k): 20" in prompt and "changed these" in prompt
    assert analyst.validate({"cv_folds": "inf"})["cv_folds"] == 5 and analyst.validate(None) == analyst.defaults()


COMBOS = [
    ("retail_sales.csv", "predict revenue", {"metric_regression": "rmse", "models_regression": ["ridge", "baseline", "random_forest"], "split_method": "time_based"}),
    ("retail_sales.csv", "predict revenue", {"metric_regression": "mae", "outliers": "clip_iqr", "encoding": "ordinal", "validation_pct": 15, "select_on": "validation_set"}),
    ("telco_churn.csv", "predict churn from the other columns", {"imbalance": "undersample_majority", "optimise_threshold": True, "cv_repeats": 2}),
    ("telco_churn.csv", "predict churn from the other columns", {"imbalance": "class_weight_balanced", "tuning": "random_search", "importance": "model_based",
                                                                 "models_classification": ["random_forest", "knn", "naive_bayes"], "metric_classification": "recall"}),
    ("telco_churn.csv", "predict contract from the other columns", {"metric_classification": "precision", "missing_categorical": "missing_category", "rare_category_pct": 5}),
]


@pytest.mark.parametrize("file,question,cfg", COMBOS)
def test_model_recipe_runs_with_settings_combinations(make_session, monkeypatch, tmp_path, file, question, cfg):
    from app import analyst, config
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    analyst.save(cfg)
    session = make_session()
    session.ingest(SAMPLES / file)
    events = list(fallback.run_turn(session, question))
    steps = [e for e in events if e["type"] == "step"]
    assert steps and steps[0]["ok"], steps[0].get("error")
    text = "\n".join(e["text"] for e in events if e["type"] == "text")
    assert "Model selected" in text
    assert "Baseline" in text.split("4. Models considered:")[1].split(";")[0]   # baseline listed first, whatever the order picked


def test_offline_answers_are_specific_and_coach(make_session):
    session = make_session()
    session.ingest(SAMPLES / "telco_churn.csv")
    text = "\n".join(e["text"] for e in fallback.run_turn(session, "how does churn differ by contract?") if e["type"] == "text")
    assert "Month-to-month: 42.8%" in text and "of 1,115" in text and "times as high" in text
    assert "### The senior analyst's read" in text and "### Build the skill" in text


def test_ai_prompt_coaches_a_newer_analyst():
    from app.prompts import build_system_prompt
    p = build_system_prompt([])
    assert "senior marketing analyst" in p and "Never be generic" in p
    assert "### The senior analyst's read" in p and "### Build the skill" in p
