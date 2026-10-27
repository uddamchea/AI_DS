"""Workspace: facts layer, contact planner, history, industry updates and their API."""
import json

import pandas as pd
import pytest
from bankish import bankish
from conftest import SAMPLES
from fastapi.testclient import TestClient

from app import config, history
from app.facts import build_facts, lookup, plan, wilson
from app.knowledge import updates


@pytest.fixture(scope="module")
def bank_facts():
    return build_facts(bankish(), "bank.csv")


def test_wilson_interval_contains_the_rate_and_handles_zero():
    lo, hi = wilson(30, 100)
    assert lo < 0.30 < hi and 0 <= lo and hi <= 1
    assert wilson(0, 0) == [0.0, 0.0]


def test_roles_on_bank_like_data(bank_facts):
    r = bank_facts["meta"]["roles"]
    assert r["kind"] == "customer_outcome"
    assert r["outcome"] == {"column": "y", "positive": "yes"}
    assert r["contacts"] == "campaign" and r["recency"] == "pdays" and r["prior_outcome"] == "poutcome"
    assert r["channel"] == "contact" and r["leakage"] == ["duration"]
    assert "duration" not in r["segment_candidates"] and "job" in r["segment_candidates"]
    assert bank_facts["meta"]["period"]["has_year"] is False


def test_bank_facts_kpis_segments_and_alerts(bank_facts):
    k = {x["id"]: x for x in bank_facts["kpis"]}
    assert k["customers"]["value"] == 6000
    cr = k["conversion_rate"]
    assert cr["ci"][0] < cr["value"] < cr["ci"][1]
    job = {r["value"]: r for r in bank_facts["segments"]["job"]}
    assert job["student"]["lift"] > 1.5 and sum(r["n"] for r in job.values()) == 6000
    ids = [a["id"] for a in bank_facts["alerts"]]
    assert ids[0] == "leakage:duration"                       # high severity first
    assert "segment_high:job=student" in ids and "sentinel:pdays" in ids
    assert bank_facts["model"]["excluded"] == ["duration"]
    assert "duration" not in [d["feature"] for d in bank_facts["model"]["top_drivers"]]
    json.dumps(bank_facts)                                     # serialisable, no NaN objects


def test_lookup_resolves_citations(bank_facts):
    assert lookup(bank_facts, "kpis.conversion_rate")["id"] == "conversion_rate"
    assert lookup(bank_facts, "segments.job.job=student")["value"] == "student"
    assert lookup(bank_facts, "alerts.leakage:duration")["severity"] == "high"
    assert lookup(bank_facts, "meta.rows") == 6000
    assert lookup(bank_facts, "kpis.nope") is None


def test_plan_respects_pool_caps_and_beats_even_split(bank_facts):
    p = plan(bank_facts, {"pool": 2000, "reserve_pct": 0.1, "alpha": 1.0, "split_by": "job"})
    assert p["reserve"] == 200 and p["allocated"] + p["unallocated"] == 1800 and p["unallocated"] == 0
    assert p["vs_even"] > 0
    top = p["rows"][0]
    assert top["value"] in ("student", "retired")
    even = plan(bank_facts, {"pool": 2000, "alpha": 0.0, "split_by": "job"})
    counts = [r["contacts"] for r in even["rows"]]
    assert max(counts) - min(counts) <= 1 and abs(even["vs_even"]) < 1e-9


def test_plan_caps_contacts_per_customer_and_excluded_segments(bank_facts):
    small = min(bank_facts["segments"]["job"], key=lambda r: r["n"])
    p = plan(bank_facts, {"pool": 100000, "reserve_pct": 0, "alpha": 1, "split_by": "job", "max_per_customer": 1})
    for r in p["rows"]:
        assert r["contacts"] <= r["n"]
    assert p["allocated"] == 6000 and p["unallocated"] == 94000
    p2 = plan(bank_facts, {"pool": 1000, "split_by": "job", "include": [small["id"]]})
    assert [r["contacts"] for r in p2["rows"] if r["id"] != small["id"]] == [0] * 5


def test_planner_refuses_campaign_level_data():
    f = build_facts(pd.read_csv(SAMPLES / "marketing_campaigns.csv"), "marketing_campaigns.csv")
    assert f["meta"]["kind"] == "campaign_performance"
    assert {"cpa", "roas", "ctr"} <= {k["id"] for k in f["kpis"]}
    with pytest.raises(ValueError):
        plan(f, {})


def test_churn_outcome_is_worded_as_churn_and_high_churn_is_a_risk():
    f = build_facts(pd.read_csv(SAMPLES / "telco_churn.csv"), "telco_churn.csv")
    assert {k["id"]: k["label"] for k in f["kpis"]}["conversion_rate"] == "Churn rate"
    highs = [a for a in f["alerts"] if a["id"].startswith("segment_high:")]
    assert highs and all(a["kind"] == "risk" for a in highs)


def test_history_save_list_get_delete_and_trim(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    monkeypatch.setattr(history, "MAX_ITEMS", 3)
    ids = [history.save("chat", f"q{i}", {"transcript": []})["id"] for i in range(5)]
    items = history.list_items()
    assert len(items) == 3 and history.get(ids[-1])["title"] == "q4"
    assert history.delete(ids[-1]) and not history.delete(ids[-1])
    with pytest.raises(KeyError):
        history.get("../etc/passwd")
    assert history.clear() == 2


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    monkeypatch.setattr(config, "KNOWLEDGE_DB", tmp_path / "kb.sqlite")
    from app.main import app

    with TestClient(app) as c:
        sid = c.post("/api/sessions").json()["session_id"]
        yield c, sid


def test_workspace_api_end_to_end(api):
    c, sid = api
    assert c.get(f"/api/sessions/{sid}/facts").status_code == 409
    assert c.post(f"/api/sessions/{sid}/samples/telco_churn").status_code == 200
    f = c.get(f"/api/sessions/{sid}/facts").json()
    assert f["meta"]["kind"] == "customer_outcome" and f["kpis"]
    p = c.post(f"/api/sessions/{sid}/plan", json={"pool": 500, "split_by": "contract", "save": True}).json()
    assert p["allocated"] == 450 and p["saved"]["kind"] == "plan"
    assert c.post(f"/api/sessions/{sid}/briefing", json={}).status_code in (404, 405)   # briefing removed
    kinds = {i["kind"] for i in c.get("/api/history").json()["items"]}
    assert kinds == {"plan"}
    r = c.post(f"/api/sessions/{sid}/facts/roles", json={"roles": {"segment_candidates": ["contract"]}}).json()
    assert list(r["segments"]) == ["contract"]
    assert c.get("/api/updates").json()["items"] == []
    assert c.get(f"/api/sessions/{sid}/industry").json()["id"] == "telecom"


def test_chat_is_saved_to_history(api):
    c, sid = api
    c.post(f"/api/sessions/{sid}/samples/telco_churn")
    c.post(f"/api/sessions/{sid}/chat", json={"message": "Give me an overview"}).read()
    items = c.get("/api/history").json()["items"]
    chat = [i for i in items if i["kind"] == "chat"]
    assert chat and chat[0]["title"] == "Give me an overview"
    full = c.get(f"/api/history/{chat[0]['id']}").json()
    assert full["transcript"][-1]["role"] == "assistant"
    assert c.delete(f"/api/history/{chat[0]['id']}").json()["deleted"]


def test_review_regressions_dotted_columns_and_empty_include():
    df = bankish(3000).rename(columns={"job": "job.type"})
    f = build_facts(df, "dotted.csv")
    rid = f["segments"]["job.type"][0]["id"]
    assert lookup(f, f"segments.job.type.{rid}")["id"] == rid
    p = plan(f, {"pool": 500, "split_by": "job.type", "include": []})
    assert p["allocated"] == 0 and not any(r["included"] for r in p["rows"])


def test_links_find_shared_ids_and_combined_insights():
    from app.links import find_links

    fr = {n: pd.read_csv(SAMPLES / f"{n}.csv") for n in ("telco_churn", "customer_survey", "marketing_campaigns")}
    fa = {n: build_facts(d, n) for n, d in fr.items()}
    r = find_links(fr, fa)
    key = [l for l in r["links"] if l["type"] == "key"]
    assert len(key) == 1 and key[0]["left_col"] == key[0]["right_col"] == "customer_id"
    assert key[0]["relation"] == "one-to-one" and key[0]["matched"] == 1500
    assert any(l["type"] == "period" and not l["overlap"] for l in r["links"])
    cols = [i["column"] for i in r["insights"]]
    assert "customer_survey.acquisition_channel" in cols
    top = r["insights"][0]
    assert top["matched_rows"] == 1500 and top["strength"] > 0
    assert all(row["n"] >= 50 for row in top["rows"])


def test_links_shared_dimension_and_no_false_keys():
    from app.links import find_links

    a = pd.DataFrame({"channel": ["Search", "Social", "Email"] * 100, "spend": range(300), "clicks": range(300),
                      "conversions": [1] * 300})
    b = pd.DataFrame({"Channel": ["search", "social", "tv"] * 100, "y": ["yes", "no"] * 150, "age": range(300)})
    fr = {"a": a, "b": b}
    r = find_links(fr, {n: build_facts(d, n) for n, d in fr.items()})
    types = {l["type"] for l in r["links"]}
    assert "dimension" in types and "key" not in types


def test_links_api_needs_two_datasets(api):
    c, sid = api
    c.post(f"/api/sessions/{sid}/samples/telco_churn")
    assert c.get(f"/api/sessions/{sid}/links").json()["links"] == []
    c.post(f"/api/sessions/{sid}/samples/customer_survey")
    r = c.get(f"/api/sessions/{sid}/links").json()
    assert r["insights"] and r["links"][0]["type"] == "key"
    f = c.get(f"/api/sessions/{sid}/facts", params={"dataset": "customer_survey"}).json()
    assert f["meta"]["dataset"] == "customer_survey.csv"


def test_build_model_joins_one_to_one_and_summarises_one_to_many():
    import numpy as np

    from app.links import build_model

    churn = pd.read_csv(SAMPLES / "telco_churn.csv")
    survey = pd.read_csv(SAMPLES / "customer_survey.csv")
    rng = np.random.default_rng(0)
    ids = churn["customer_id"].sample(500, random_state=1)
    tickets = pd.DataFrame({"customer_id": rng.choice(ids, 2000), "topic": rng.choice(["billing", "outage"], 2000),
                            "minutes": rng.integers(1, 60, 2000)})
    camp = pd.read_csv(SAMPLES / "marketing_campaigns.csv")
    m = build_model({"tickets": tickets, "survey": survey, "telco": churn, "camp": camp},
                    {"telco": {"outcome": {"column": "churn"}}})
    f = m["frame"]
    assert m["base"] == "telco" and len(f) == len(churn) and m["unlinked"] == ["camp"]
    assert {"acquisition_channel", "in_survey", "tickets_count", "tickets_total_minutes", "tickets_top_topic", "in_tickets"} <= set(f.columns)
    assert f["tickets_count"].sum() == 2000 and (f["in_survey"] == "yes").sum() == 1500
    rel = {s["table"]: s["relation"] for s in m["steps"]}
    assert rel == {"survey": "one row each", "tickets": "many rows each"}


def test_combined_dataset_is_built_on_upload_and_used_by_pages_and_chat(api):
    from app.prompts import build_system_prompt
    from app.sessions import manager

    c, sid = api
    c.post(f"/api/sessions/{sid}/samples/telco_churn")
    r = c.post(f"/api/sessions/{sid}/samples/customer_survey").json()
    names = [d["name"] for d in r["datasets"]]
    assert names[-1] == "combined" and r["datasets"][-1]["model"]["base"] == "telco_churn"
    f = c.get(f"/api/sessions/{sid}/facts", params={"dataset": "combined"}).json()
    assert "acquisition_channel" in f["segments"] and f["meta"]["rows"] == 2000
    assert "would_recommend" in f["segments"]
    links = c.get(f"/api/sessions/{sid}/links").json()
    assert [x["name"] for x in links["datasets"]] == ["telco_churn", "customer_survey"]
    prompt = build_system_prompt(manager.get(sid).datasets)
    assert "How the files connect" in prompt and "`combined`" in prompt


RSS = b"""<?xml version="1.0"?><rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel>
<item><title>New cookie consent guidance</title><link>https://www.bankingdive.com/news/a</link>
<pubDate>Tue, 14 Oct 2026 10:00:00 GMT</pubDate><description>&lt;p&gt;Privacy and consent update for measurement.&lt;/p&gt;</description>
<media:content url="https://www.bankingdive.com/img/a.jpg" medium="image"/></item>
<item><title>Deposit rates rise</title><category>Deposits</category><link>https://www.bankingdive.com/news/b</link>
<description>&lt;img src="/img/b.png"&gt; Banks compete for deposits.</description></item>
<item><title>No picture here</title><link>https://www.bankingdive.com/news/c</link><pubDate>Wed, 15 Oct 2026 10:00:00 GMT</pubDate></item>
<item><title>Off-site link</title><link>https://evil.example/x</link></item>
</channel></rss>"""


def test_detect_industry_from_columns_values_and_file_name():
    tel = updates.detect_industry(["customer_id", "tenure_months", "contract", "internet_service", "monthly_charges", "churn"], ["Fiber", "DSL"], "telco.csv")
    assert tel["id"] == "telecom" and tel["confident"]
    vague = updates.detect_industry(["customer_id", "acquisition_channel", "score"], [], "survey.csv")
    assert not vague["confident"]
    assert updates.detect_industry(["a", "b"], [], "x.csv")["id"] is None


def test_resolve_known_and_custom_industries():
    iid, label, feeds = updates.resolve("banking")
    assert iid == "banking" and any("bankingdive" in u for _, u in feeds)
    iid, label, feeds = updates.resolve("Luxury fashion")
    assert iid == "custom:luxury-fashion" and label == "Luxury fashion"
    assert feeds[0][0] == "Google News" and "luxury+fashion" in feeds[0][1].lower()


def test_parse_feed_pictures_dates_topics_and_own_domain_only():
    src = updates._source_for("Banking Dive", "https://www.bankingdive.com/feeds/news/")
    items = {i["title"]: i for i in updates.parse_feed(RSS, "Banking Dive", src.owns, "banking")}
    assert set(items) == {"New cookie consent guidance", "Deposit rates rise", "No picture here"}
    a = items["New cookie consent guidance"]
    assert a["image"] == "https://www.bankingdive.com/img/a.jpg" and a["published"] == "2026-10-14"
    assert {"cookie consent", "consent guidance", "cookie"} <= set(a["tags"]) and a["industry"] == "banking"
    assert items["Deposit rates rise"]["image"] == "https://www.bankingdive.com/img/b.png"
    assert items["No picture here"]["image"] == ""


def test_og_image_reads_either_attribute_order():
    page = b'<html><head><meta content="https://x.com/p.jpg" property="og:image"></head></html>'
    assert updates.og_image(page, "https://x.com/a") == "https://x.com/p.jpg"
    assert updates.og_image(b"<meta property='og:image' content='http://x.com/insecure.jpg'>", "https://x.com/a") == ""


def test_updates_sync_fills_missing_pictures_and_skips_blocked_feeds(tmp_path, monkeypatch):
    from app.knowledge.fetcher import Blocked

    monkeypatch.setattr(config, "KNOWLEDGE_DB", tmp_path / "kb.sqlite")
    calls = []

    class Fake:
        def __init__(self, sources):
            self.domains = [d for s in sources for d in s.domains]

        def get(self, url):
            calls.append(url)
            if "bankingdive.com/feeds" in url:
                return type("F", (), {"body": RSS})()
            if url.endswith("/news/c"):
                return type("F", (), {"body": b'<meta property="og:image" content="https://www.bankingdive.com/og/c.jpg">'})()
            if "thefinancialbrand" in url:
                raise Blocked("disallowed by robots.txt")
            raise OSError("down")

        def close(self):
            pass

    st = updates.sync("banking", fetcher_cls=Fake, log=lambda m: None)
    assert st["industry"]["id"] == "banking"
    assert st["feeds"]["Banking Dive"]["new"] == 3 and "skipped" in st["feeds"]["The Financial Brand"]
    assert "error" in st["feeds"]["Payments Dive"] and st["fetched_at"]
    assert updates.last_fetched("banking") == st["fetched_at"]
    got = {i["title"]: i for i in updates.items(industry="banking")}
    assert got["No picture here"]["image"] == "https://www.bankingdive.com/og/c.jpg"
    assert updates.items(industry="retail") == []


def test_updates_sync_stops_at_the_time_limit(tmp_path, monkeypatch):
    import time as _t

    monkeypatch.setattr(config, "KNOWLEDGE_DB", tmp_path / "kb.sqlite")

    class Slow:
        def __init__(self, sources):
            self.slow = "bankingdive" in sources[0].domains[0]

        def get(self, url):
            if self.slow:
                _t.sleep(2)
            return type("F", (), {"body": RSS.replace(b"bankingdive", b"paymentsdive")})()

        def close(self):
            pass

    t0 = _t.monotonic()
    st = updates.sync("banking", fetcher_cls=Slow, log=lambda m: None, time_limit=0.5)
    assert _t.monotonic() - t0 < 1.5
    assert "no answer within" in st["feeds"]["Banking Dive"]["skipped"]
    assert st["feeds"]["Payments Dive"]["items"] == 3


def test_date_range_on_month_and_date_columns():
    from app.facts import apply_range, date_bounds, detect_roles

    bank = bankish(3000)
    r = detect_roles(bank)
    b = date_bounds(bank, r)
    assert b["kind"] == "month" and b["min"] == "may" and b["max"] == "nov"
    part = apply_range(bank, r, {"from": "jun", "to": "aug"})
    assert set(part["month"]) == {"jun", "jul", "aug"}
    churn = pd.read_csv(SAMPLES / "telco_churn.csv")
    rc = detect_roles(churn)
    assert date_bounds(churn, rc)["kind"] == "date"
    part = apply_range(churn, rc, {"from": "2023-01-01", "to": "2023-12-31"})
    d = pd.to_datetime(part["signup_date"])
    assert len(part) and d.min() >= pd.Timestamp("2023-01-01") and d.max() <= pd.Timestamp("2023-12-31")
    assert apply_range(churn, rc, None) is churn


def test_range_api_filters_every_page_and_tells_ask(api):
    from app.prompts import build_system_prompt
    from app.sessions import manager

    c, sid = api
    c.post(f"/api/sessions/{sid}/samples/telco_churn")
    full = c.get(f"/api/sessions/{sid}/facts").json()
    assert full["meta"]["date_bounds"]["kind"] == "date" and full["meta"]["date_range"] is None
    c.post(f"/api/sessions/{sid}/range", json={"start": "2023-01-01", "end": "2023-12-31"})
    f = c.get(f"/api/sessions/{sid}/facts").json()
    assert f["meta"]["rows"] < full["meta"]["rows"] == f["meta"]["rows_total"]
    assert f["meta"]["date_range"] == {"from": "2023-01-01", "to": "2023-12-31"}
    p = c.post(f"/api/sessions/{sid}/plan", json={"pool": 300, "split_by": "contract"}).json()
    assert sum(r["n"] for r in p["rows"]) == f["meta"]["rows"]
    assert "2023-01-01" in build_system_prompt(manager.get(sid).datasets, manager.get(sid).date_ranges)
    bank = bankish(2000)
    import io
    c.post(f"/api/sessions/{sid}/upload", files={"files": ("bank.csv", io.BytesIO(bank.to_csv(index=False).encode()), "text/csv")})
    fb = c.get(f"/api/sessions/{sid}/facts", params={"dataset": "bank"}).json()
    assert fb["meta"]["date_range"] is None and fb["meta"]["date_bounds"]["kind"] == "month"   # other file unaffected
    c.post(f"/api/sessions/{sid}/range", json={"dataset": "bank", "start": "jun", "end": "aug"})
    assert c.get(f"/api/sessions/{sid}/facts", params={"dataset": "bank"}).json()["meta"]["period"]["label"].startswith("Jun–Aug")
    c.post(f"/api/sessions/{sid}/range", json={"dataset": "telco_churn"})
    assert c.get(f"/api/sessions/{sid}/facts", params={"dataset": "telco_churn"}).json()["meta"]["rows"] == full["meta"]["rows"]
    c.post(f"/api/sessions/{sid}/range", json={"dataset": "telco_churn", "start": "2030-01-01"})
    assert c.get(f"/api/sessions/{sid}/facts", params={"dataset": "telco_churn"}).status_code == 400


def test_fatigue_by_segment_for_the_campaign_planner(bank_facts):
    by = bank_facts["fatigue"]["by_segment"]
    assert "job=student" in by and by["job=student"][0]["k"] == 1
    assert all(p["n"] >= 30 for p in by["job=student"])
    assert all(len(bank_facts["segments"][c]) for c in {k.split("=")[0] for k in by})


def test_topics_are_meaning_based_themes_from_fetched_articles():
    its = [{"title": "Google faces antitrust ruling on ad tech", "summary": ""},
           {"title": "FTC fines data broker over consent", "summary": "privacy"},
           {"title": "Netflix expands its ad-supported streaming tier", "summary": ""},
           {"title": "Roku launches new CTV ad formats", "summary": ""},
           {"title": "Big brands bet billions", "summary": ""}]
    t = {x["topic"]: x["count"] for x in updates.topics_from(its, "advertising")}
    assert t["Regulation & legal"] == 2 and t["CTV & streaming"] == 2
    assert not any(k in t for k in ("big", "billion", "google"))   # no single headline words
    assert all(n >= 2 for n in t.values())


def test_funnel_files_lead_table_is_main_and_deals_define_conversion():
    """Olist-style funnel: leads, then closed deals (subset), then many order items per seller."""
    import numpy as np

    from app.links import build_model

    rng = np.random.default_rng(3)
    leads = pd.DataFrame({"mql_id": [f"m{i:05d}" for i in range(3000)],
                          "first_contact_date": pd.to_datetime("2017-06-01") + pd.to_timedelta(rng.integers(0, 365, 3000), "D"),
                          "origin": rng.choice(["organic_search", "paid_search", "social"], 3000)})
    won = leads.sample(400, random_state=1)
    closed = pd.DataFrame({"mql_id": won["mql_id"].to_numpy(), "seller_id": [f"s{i:04d}" for i in range(400)],
                           "business_segment": rng.choice(["home", "beauty"], 400), "won_date": "2018-01-01"})
    items = pd.DataFrame({"order_id": [f"o{i:06d}" for i in range(5000)], "seller_id": rng.choice(closed["seller_id"], 5000),
                          "price": rng.gamma(2, 50, 5000).round(2)})
    big = pd.DataFrame({"order_id": items["order_id"], "status": "delivered"})   # largest file, linked only to items
    m = build_model({"leads": leads, "closed": closed, "items": items, "orders": big})
    assert m["base"] == "leads"                                   # first uploaded, not the largest
    f = build_facts(m["frame"], "combined")
    assert f["meta"]["roles"]["outcome"] == {"column": "in_closed", "positive": "yes"}
    assert {k["id"]: k["value"] for k in f["kpis"]}["conversions"] == 400
    leak = set(f["meta"]["roles"]["leakage"])
    assert {"business_segment", "seller_id", "items_count"} <= leak and "origin" not in leak
    assert list(f["segments"]) == ["origin"]
    assert [a["id"] for a in f["alerts"]][0] == "leakage:joined"   # one alert, not one per column


def test_ad_platform_star_schema_daily_table_is_main_and_lookups_join(tmp_path):
    """sqlshed-style: channels (9) <- campaigns <- ad_groups <- daily performance; conversions stay separate."""
    import datetime
    import decimal

    import numpy as np

    from app.links import build_model
    from app.loaders import read_tables

    rng = np.random.default_rng(5)
    channels = pd.DataFrame({"channel_id": range(1, 10), "channel_name": [f"ch{i}" for i in range(1, 10)]})
    campaigns = pd.DataFrame({"campaign_id": range(1, 41), "channel_id": rng.integers(1, 10, 40), "objective": rng.choice(["acq", "ret"], 40)})
    groups = pd.DataFrame({"ad_group_id": range(1, 201), "campaign_id": rng.integers(1, 41, 200), "status": rng.choice(["active", "paused"], 200)})
    n = 4000
    daily = pd.DataFrame({"performance_id": range(n), "ad_group_id": rng.integers(1, 201, n),
                          "activity_date": [datetime.date(2024, 1, 1) + datetime.timedelta(days=int(d)) for d in rng.integers(0, 700, n)],
                          "impressions": rng.integers(0, 5000, n), "clicks": rng.integers(0, 50, n),
                          "spend": [decimal.Decimal(str(round(v, 2))) for v in rng.gamma(2, 20, n)],
                          "conversions": rng.integers(0, 3, n), "conversion_value": [decimal.Decimal("12.50")] * n})
    conv = pd.DataFrame({"conversion_id": range(800), "ad_group_id": rng.integers(1, 201, 800), "revenue": 10.0})
    p = tmp_path / "daily.parquet"
    daily.to_parquet(p)
    (_, loaded), = read_tables(p)
    assert pd.api.types.is_float_dtype(loaded["spend"]) and pd.api.types.is_datetime64_any_dtype(loaded["activity_date"])
    frames = {"channels": channels, "campaigns": campaigns, "ad_groups": groups, "daily": loaded, "conversions": conv}
    from app.facts import detect_roles
    m = build_model(frames, {k: detect_roles(v) for k, v in frames.items()})
    assert m["base"] == "daily" and len(m["frame"]) == n
    assert {"status", "objective", "channel_name"} <= set(m["frame"].columns)
    assert m["unlinked"] == ["conversions"]                      # many-per-ad-group onto many-per-ad-group: not joined
    f = build_facts(m["frame"], "combined")
    k = {x["id"]: x["value"] for x in f["kpis"]}
    assert f["meta"]["kind"] == "campaign_performance" and abs(k["roas"] - 12.5 * n / loaded["spend"].sum()) < 1e-9
    assert abs(k["ctr"] - loaded["clicks"].sum() / loaded["impressions"].sum()) < 1e-12   # totals, not averaged daily rates


def test_modeling_trains_explains_and_answers_what_if():
    from app import modeling
    from app.facts import detect_roles

    df = bankish(5000)
    bundle, rep = modeling.train(df, detect_roles(df))
    assert rep["target"] == "y" and rep["positive"] == "yes" and "duration" in rep["excluded"]
    assert 0.5 < rep["auc"] <= 1 and rep["drivers"][0]["feature"] in ("poutcome", "job")
    assert rep["gains"][-1]["cum_share"] == pytest.approx(1.0) and "ranks a real yes" in rep["plain"]
    hi = modeling.predict_one(bundle, {"poutcome": "success", "job": "student"})
    lo = modeling.predict_one(bundle, {"poutcome": "unknown", "job": "blue-collar"})
    assert 0 <= lo < hi <= 1
    with pytest.raises(ValueError):
        modeling.train(df, {}, target="job")      # not yes/no


def test_model_api_scores_every_row_and_what_if(api):
    c, sid = api
    c.post(f"/api/sessions/{sid}/samples/telco_churn")
    assert c.post(f"/api/sessions/{sid}/model/predict", json={"values": {}}).status_code == 409
    r = c.post(f"/api/sessions/{sid}/model", json={}).json()
    assert r["target"] == "churn" and len(r["top_rows"]["rows"]) == 25
    scores = [row[-1] for row in r["top_rows"]["rows"]]
    assert scores == sorted(scores, reverse=True)
    csv_text = c.get(r["download"]).text
    assert csv_text.splitlines()[0].endswith("score,rank") and len(csv_text.splitlines()) == 2001
    p = c.post(f"/api/sessions/{sid}/model/predict", json={"values": {"contract": "Month-to-month"}}).json()["probability"]
    q = c.post(f"/api/sessions/{sid}/model/predict", json={"values": {"contract": "Two year"}}).json()["probability"]
    assert p > q


def test_remove_and_replace_datasets(api):
    import io

    c, sid = api
    c.post(f"/api/sessions/{sid}/samples/telco_churn")
    c.post(f"/api/sessions/{sid}/samples/customer_survey")
    names = lambda r: [d["name"] for d in r["datasets"]]   # noqa: E731
    assert c.delete(f"/api/sessions/{sid}/datasets/combined").status_code == 400
    r = c.delete(f"/api/sessions/{sid}/datasets/customer_survey").json()
    assert names(r) == ["telco_churn"]                      # combined disappears with its partner
    small = pd.read_csv(SAMPLES / "telco_churn.csv").head(500).to_csv(index=False).encode()
    r = c.post(f"/api/sessions/{sid}/upload", params={"replace": "same"},
               files={"files": ("telco_churn.csv", io.BytesIO(small), "text/csv")}).json()
    assert names(r) == ["telco_churn"] and r["datasets"][0]["rows"] == 500 and r["datasets"][0]["filename"] == "telco_churn.csv"
    assert c.get(f"/api/sessions/{sid}/facts").json()["meta"]["rows"] == 500   # no stale cached numbers
    bad = c.post(f"/api/sessions/{sid}/upload", params={"replace": "telco_churn"},
                 files={"files": ("x.exe", io.BytesIO(b"nope"), "application/octet-stream")})
    assert bad.status_code == 400
    assert c.get(f"/api/sessions/{sid}").json()["datasets"][0]["rows"] == 500    # a rejected upload keeps the old file


def test_chart_stylist_recolors_any_chart_to_backstory_colors():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import to_hex

    from app import plotstyle

    plotstyle.apply()
    fig, (a, b) = plt.subplots(1, 2)
    a.bar(["x", "y"], [3, 4], color="red", label="sales")
    a.plot([0, 1], [2, 3], color="green", label="trend")
    a.axhline(1, color="gray")                       # neutral reference line stays gray
    a.set_title("Sales by store")
    a.legend()
    im = b.imshow([[0, 1], [1, 0]], cmap="viridis")
    plotstyle.restyle(fig)
    assert to_hex(a.patches[0].get_facecolor()) == plotstyle.PALETTE[0]        # first colour seen -> blue
    assert to_hex(a.get_lines()[0].get_color()) == plotstyle.PALETTE[1]        # second -> orange
    assert to_hex(a.get_lines()[1].get_color()) == "#808080"
    assert im.get_cmap().name == "ds_seq"
    assert a.get_title(loc="left") == "Sales by store" and a.get_title() == ""
    handles = a.get_legend().legend_handles
    assert {to_hex(h.get_facecolor()) if not hasattr(h, "get_linestyle") or h.__class__.__name__ != "Line2D" else to_hex(h.get_color()) for h in handles} == set(plotstyle.PALETTE[:2])
    plt.close(fig)


def test_chart_stylist_left_aligns_fig_text_title():
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from app import plotstyle
    fig, ax = plt.subplots()
    ax.bar(["a", "b"], [1, 2])
    t = fig.text(0.5, 0.95, "Big centred title", ha="center", fontsize=16, fontweight="bold")
    note = fig.text(0.5, 0.02, "Source: sample", ha="center", fontsize=8)
    plotstyle.restyle(fig)
    assert t.get_horizontalalignment() == "left" and t.get_fontsize() == 12
    assert note.get_horizontalalignment() == "center"
    plt.close(fig)


def _olist_like():
    import numpy as np
    import pandas as pd
    rng = np.random.default_rng(0)
    n = 2000
    leads = pd.DataFrame({"mql_id": [f"m{i}" for i in range(n)],
                          "first_contact_date": pd.date_range("2017-06-01", periods=n, freq="4h"),
                          "origin": rng.choice(["social", "paid_search", "organic_search", "unknown"], n)})
    won = leads.sample(210, random_state=1)
    deals = pd.DataFrame({"mql_id": won["mql_id"].values, "seller_id": [f"s{i}" for i in range(210)],
                          "business_segment": rng.choice(["pets", "home"], 210)})
    sellers = pd.DataFrame({"seller_id": [f"s{i}" for i in range(400)], "seller_state": rng.choice(["SP", "RJ"], 400)})
    orders = pd.DataFrame({"order_id": [f"o{i}" for i in range(3000)], "customer_id": [f"c{i}" for i in range(3000)],
                           "order_status": "delivered"})
    customers = pd.DataFrame({"customer_id": [f"c{i}" for i in range(3000)], "customer_city": rng.choice(["a", "b"], 3000)})
    return {"orders": orders, "customers": customers, "sellers": sellers, "deals": deals, "leads": leads}


def test_combined_model_does_not_depend_on_upload_order():
    from app import links
    from app.facts import detect_roles
    frames = _olist_like()
    results = []
    for order in (list(frames), list(reversed(frames))):
        fr = {k: frames[k] for k in order}
        m = links.build_model(fr, {n: detect_roles(f) for n, f in fr.items()})
        results.append((m["base"], list(m["frame"].columns)))
    assert results[0] == results[1]
    assert results[0][0] == "leads"   # the funnel table with a real yes/no outcome (in_deals), not orders


def test_combined_model_base_does_not_depend_on_file_names():
    from app import links
    from app.facts import detect_roles
    frames = _olist_like()
    frames["zleads"] = frames.pop("leads")
    m = links.build_model(frames, {n: detect_roles(f) for n, f in frames.items()})
    assert m["base"] == "zleads"


def test_combined_model_ignores_order_detail_files_as_outcome():
    import numpy as np
    import pandas as pd
    from app import links
    from app.facts import detect_roles
    frames = _olist_like()
    rng = np.random.default_rng(2)
    frames["olist_order_items"] = pd.DataFrame({"order_id": [f"o{i}" for i in rng.integers(0, 2980, 3500)],
                                                 "price": rng.random(3500) * 50})
    frames["olist_order_reviews"] = pd.DataFrame({"order_id": [f"o{i}" for i in range(2970)],
                                                   "review_score": rng.integers(1, 6, 2970)})
    for order in (list(frames), list(reversed(frames))):
        fr = {k: frames[k] for k in order}
        m = links.build_model(fr, {n: detect_roles(f) for n, f in fr.items()})
        assert m["base"] == "leads"


def test_value_breakdown_finds_channel_value_and_top_groups():
    import numpy as np
    import pandas as pd
    from app.facts import build_facts
    r = np.random.default_rng(3)
    n = 3000
    ch = r.choice(["Email", "Social", "Referral"], n)
    age = r.choice(["18-34", "35-54", "55+"], n)
    base = {"Email": 100, "Social": 40, "Referral": 200}
    amt = np.array([base[c] for c in ch]) * (1 + (age == "35-54"))
    bought = r.random(n) < 0.6
    df = pd.DataFrame({"acquisition_channel": ch, "age_group": age, "purchase_amount": np.where(bought, amt, 0),
                       "purchased": np.where(bought, "yes", "no")})
    f = build_facts(df, "shop")
    v = f["value"]
    assert "purchase_amount" not in f["segments"]
    assert not any("purchase_amount" in str(a.get("fact_refs")) for a in f["alerts"])
    assert v["column"] == "purchase_amount" and v["channel"] == "acquisition_channel" and v["demo"] == "age_group"
    assert max(v["dims"]["acquisition_channel"], key=lambda x: x["avg"])["value"] == "Referral"
    assert v["top"][0]["value"] == "Referral · 35-54" and len(v["summary"]) >= 3


def test_facts_without_yes_no_track_the_main_number():
    import pandas as pd
    from pathlib import Path
    from app.facts import build_facts
    f = build_facts(pd.read_csv(Path(__file__).resolve().parents[1] / "sample_data" / "retail_sales.csv"), "retail_sales")
    assert f["meta"]["kind"] == "metric" and f["meta"]["metric"]["column"] == "revenue"
    assert [k["id"] for k in f["kpis"]][:3] == ["customers", "conversion_rate", "conversions"]
    s = build_facts(pd.read_csv(Path(__file__).resolve().parents[1] / "sample_data" / "customer_survey.csv"), "survey")
    assert s["meta"]["metric"]["label"] == "satisfaction" and "conversions" not in [k["id"] for k in s["kpis"]]
    import pytest
    from app.facts import plan
    with pytest.raises(Exception):
        plan(f, {})
    assert f.get("trend") and "category" in f["segments"] and "region" in f["segments"]
    assert "units" not in f["segments"] and "unit_price" not in f["segments"]   # parts of revenue, not drivers
    assert f["alerts"] and f.get("value")


def test_metric_mode_splits_revenue_by_traits_not_other_results():
    import numpy as np
    import pandas as pd
    from app.facts import build_facts
    r = np.random.default_rng(5)
    n = 3000
    clicks = r.integers(100, 15000, n)
    df = pd.DataFrame({"Campaign_ID": range(n), "Campaign_Type": r.choice(["Email", "Social", "Search"], n),
                       "Channel_Used": r.choice(["Google", "Meta", "TikTok"], n), "Duration": r.integers(5, 60, n),
                       "Clicks": clicks, "Conversions": clicks // 10, "ROI": r.random(n) * 80,
                       "Acquisition_Cost": r.random(n) * 90, "Revenue": clicks * 40.0 + r.random(n) * 1e5,
                       "Date": pd.date_range("2024-07-01", periods=n, freq="3h")})
    f = build_facts(df, "camp")
    assert f["meta"]["metric"]["label"] == "revenue"
    assert not {"Clicks", "Conversions", "ROI", "Acquisition_Cost"} & set(f["segments"])
    assert {"Campaign_Type", "Channel_Used"} <= set(f["segments"])
    assert all("Clicks" not in a["title"] for a in f["alerts"])


def test_missing_cells_are_filled_sensibly_and_reported():
    import numpy as np
    import pandas as pd
    from app.cleaning import fill_missing, summary
    from app.facts import build_facts
    r = np.random.default_rng(1)
    n = 1000
    df = pd.DataFrame({"id": [f"c{i}" for i in range(n)], "date": pd.date_range("2024-01-01", periods=n, freq="8h"),
                       "channel": r.choice(["Email", "Social"], n), "region": r.choice(["N", "S", "E"], n),
                       "clicks": r.integers(1, 100, n).astype(float), "spend_share": r.random(n),
                       "notes": [f"note {i}" for i in range(n)], "revenue": r.lognormal(5, 1, n)})
    for c, share in [("date", 0.2), ("channel", 0.02), ("region", 0.15), ("clicks", 0.1), ("spend_share", 0.1), ("notes", 0.1), ("revenue", 0.05)]:
        df.loc[r.random(n) < share, c] = np.nan
    out, ch = fill_missing(df)
    by = {c["column"]: c for c in ch}
    assert by["revenue"]["action"] == "removed rows" and out["revenue"].notna().all()
    assert by["date"]["action"] == "left blank" and by["notes"]["action"] == "left blank"
    assert out["region"].eq("Unknown").any() and not out["channel"].isna().any()
    assert out["clicks"].notna().all() and (out["clicks"] == out["clicks"].round()).all()
    assert "filled" in summary(ch) and "removed" in summary(ch)
    f = build_facts(out, "shop")
    assert f.get("trend")   # 20% blank dates no longer hide the trend


def test_funnel_helpers_label_stages_against_the_top_and_prompt_has_marketer_playbook():
    import matplotlib
    matplotlib.use("Agg")
    import pandas as pd
    from app import plotstyle
    from app.prompts import build_system_prompt
    fig = plotstyle.funnel_chart(["Impressions", "Clicks", "Conversions"], [1000, 100, 10], "Funnel")
    texts = [t.get_text() for t in fig.axes[0].texts]
    assert any("1.0% of impressions" in t for t in texts) and any("of the previous stage" in t for t in texts)
    df = pd.DataFrame({"Channel_Used": ["A", "A", "B"], "Impressions": [100, 100, 100], "Clicks": [10, 10, 2]})
    assert plotstyle.funnel_by(df, ["Impressions", "Clicks"], "Channel_Used").axes
    p = build_system_prompt([])
    assert "funnel_chart" in p and "**Assumptions:**" in p and "Can I trust this" in p
