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
