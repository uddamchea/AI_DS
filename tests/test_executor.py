from conftest import SAMPLES


def test_ingest_profiles_and_loads(make_session):
    session = make_session()
    added = session.ingest(SAMPLES / "telco_churn.csv")
    assert added[0]["name"] == "telco_churn"
    kinds = {c["name"]: c["kind"] for c in added[0]["profile"]["columns"]}
    assert kinds["signup_date"] == "datetime"      # auto-detected from a date-like column
    assert kinds["customer_id"] == "id"
    assert kinds["monthly_charges"] == "numeric"
    r = session.worker.run("print(df.shape, list(dfs))")
    assert r["ok"], r["error"]
    assert "(2000, 9)" in r["stdout"] and "telco_churn" in r["stdout"]


def test_state_persists_between_runs(make_session):
    session = make_session()
    session.ingest(SAMPLES / "retail_sales.csv")
    assert session.worker.run("x = 41")["ok"]
    r = session.worker.run("x + 1")  # notebook-style echo of the last expression
    assert r["ok"] and r["stdout"].strip() == "42"


def test_figure_and_table_capture(make_session):
    session = make_session()
    session.ingest(SAMPLES / "retail_sales.csv")
    r = session.worker.run(
        "g = df.groupby('region')['revenue'].sum().sort_values()\n"
        "g.plot.barh(title='Revenue by region')\n"
        "show_table(g.reset_index(), title='Revenue')\n"
    )
    assert r["ok"], r["error"]
    assert len(r["figures"]) == 1 and (session.dir / "outputs" / r["figures"][0]).exists()
    assert r["tables"][0]["columns"] == ["region", "revenue"]
    assert r["tables"][0]["total_rows"] == 4


def test_error_is_reported_with_traceback(make_session):
    session = make_session()
    r = session.worker.run("1/0")
    assert not r["ok"] and "ZeroDivisionError" in r["error"]
    assert session.worker.run("print('still alive')")["ok"]


def test_timeout_restarts_worker_and_reloads_data(make_session):
    session = make_session()
    session.ingest(SAMPLES / "retail_sales.csv")
    r = session.worker.run("import time; time.sleep(30)", timeout=2)
    assert not r["ok"] and "timed out" in r["error"]
    r = session.worker.run("print(len(df))")
    assert r["ok"] and "1500" in r["stdout"]


def test_memory_cap_fails_gracefully(make_session):
    session = make_session()
    r = session.worker.run("a = bytearray(10 * 1024**3)")
    assert not r["ok"]
    assert session.worker.run("print('ok')")["ok"]
