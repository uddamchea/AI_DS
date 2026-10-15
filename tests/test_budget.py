"""Token-saving features: caching markers, usage accounting, budget cap, offline-first, history."""
import base64
import copy
import io
from types import SimpleNamespace as NS

import pytest
from conftest import SAMPLES

from app import agent, budget, config


def _text(t):
    return NS(type="text", text=t)


def _tool(id_, code):
    return NS(type="tool_use", id=id_, name="run_python", input={"code": code})


def _usage(i=1000, o=100, w=0, r=0):
    return NS(input_tokens=i, output_tokens=o, cache_creation_input_tokens=w, cache_read_input_tokens=r)


class FakeClient:
    def __init__(self, script):
        self.script, self.requests = list(script), []
        self.messages = NS(create=self._create)

    def _create(self, **kw):
        self.requests.append(copy.deepcopy(kw))
        content, stop, usage = self.script.pop(0)
        return NS(content=content, stop_reason=stop, usage=usage)


def _patch(monkeypatch, script):
    fake = FakeClient(script)
    monkeypatch.setattr(agent.anthropic, "Anthropic", lambda **kw: fake)
    return fake


def _forbid_model(monkeypatch):
    def boom(**kw):
        raise AssertionError("the model must not be called")
    monkeypatch.setattr(agent.anthropic, "Anthropic", boom)


# ---- usage accounting -----------------------------------------------------------------
def test_weighted_usage_uses_price_ratios():
    u = budget.Usage()
    u.add_response(_usage(i=1000, o=100, w=2000, r=10_000))
    assert u.weighted() == round(1000 + 100 * 5 + 2000 * 1.25 + 10_000 * 0.1)
    assert budget.Usage.from_dict(u.to_dict()) == u


def test_caching_markers_and_usage_events(make_session, monkeypatch):
    s = make_session()
    s.ingest(SAMPLES / "telco_churn.csv")
    fake = _patch(monkeypatch, [
        ([_tool("t1", "print(df.shape)")], "tool_use", _usage(3000, 200, w=2500)),
        ([_text("2,000 rows.")], "end_turn", _usage(300, 80, r=2500)),
    ])
    events = list(agent.run_turn(s, "how big is this dataset and what is in it?"))
    for req in fake.requests:
        assert req["system"][0]["cache_control"] == {"type": "ephemeral"}
        assert req["messages"][-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in str(s.messages)  # stored history stays clean
    ev = events[-1]
    assert ev["type"] == "usage" and not ev["offline"]
    assert ev["turn"]["cache_read"] == 2500 and ev["turn"]["calls"] == 2
    assert ev["session_tokens"] == s.usage.weighted() > 0


def test_caching_can_be_disabled(make_session, monkeypatch):
    s = make_session()
    s.ingest(SAMPLES / "telco_churn.csv")
    monkeypatch.setattr(config, "PROMPT_CACHING", False)
    fake = _patch(monkeypatch, [([_text("hi")], "end_turn", _usage())])
    list(agent.run_turn(s, "what is a p-value in general?"))
    assert isinstance(fake.requests[0]["system"], str)
    assert "cache_control" not in str(fake.requests[0]["messages"])


# ---- budget cap -----------------------------------------------------------------------
def test_budget_exhausted_falls_back_to_builtin_analysis(make_session, monkeypatch):
    s = make_session()
    s.ingest(SAMPLES / "telco_churn.csv")
    monkeypatch.setattr(config, "SESSION_TOKEN_BUDGET", 5000)
    s.usage.input = 6000
    _forbid_model(monkeypatch)
    events = list(agent.run_turn(s, "give me an overview"))
    assert "token budget" in events[0]["text"]
    assert any(e["type"] == "figure" for e in events)
    assert events[-1]["type"] == "usage" and events[-1]["offline"]


def test_budget_crossed_mid_question_forces_conclusion(make_session, monkeypatch):
    s = make_session()
    s.ingest(SAMPLES / "telco_churn.csv")
    monkeypatch.setattr(config, "SESSION_TOKEN_BUDGET", 5000)
    fake = _patch(monkeypatch, [
        ([_tool("t1", "print(1)")], "tool_use", _usage(9000, 100)),   # pushes past the cap
        ([_text("Here is what I have.")], "end_turn", _usage(100, 50)),
    ])
    events = list(agent.run_turn(s, "explain every pattern you can find"))
    assert fake.requests[1]["tool_choice"] == {"type": "none"}
    assert events[-2]["text"].startswith("Here is what")


# ---- offline-first --------------------------------------------------------------------
def test_offline_first_answers_simple_requests_for_free(make_session, monkeypatch):
    s = make_session()
    s.ingest(SAMPLES / "telco_churn.csv")
    monkeypatch.setattr(config, "OFFLINE_FIRST", True)
    _forbid_model(monkeypatch)
    events = list(agent.run_turn(s, "show correlations"))
    assert any(e["type"] == "figure" for e in events)
    assert any("no AI tokens" in e.get("text", "") for e in events)
    assert events[-1]["type"] == "usage" and events[-1]["session"]["offline_turns"] == 1
    assert s.usage.weighted() == 0
    # The model can still refer back to it on the next question.
    assert [m["role"] for m in s.messages] == ["user", "assistant"]
    assert "Correlations" in s.messages[1]["content"][0]["text"]


@pytest.mark.parametrize("text", [
    "why do customers churn?",                       # reasoning -> model
    "show correlations and explain what they mean",  # reasoning keyword -> model
    "tell me how tenure and monthly charges vary for customers who left the company recently",  # too long
])
def test_offline_first_defers_complex_requests_to_the_model(make_session, monkeypatch, text):
    s = make_session()
    s.ingest(SAMPLES / "telco_churn.csv")
    monkeypatch.setattr(config, "OFFLINE_FIRST", True)
    fake = _patch(monkeypatch, [([_text("ok")], "end_turn", _usage())])
    list(agent.run_turn(s, text))
    assert len(fake.requests) == 1


# ---- history --------------------------------------------------------------------------
def _turn(i, steps=2):
    msgs = [{"role": "user", "content": f"q{i}"}]
    for k in range(steps):
        msgs.append({"role": "assistant", "content": [
            {"type": "text", "text": f"thinking {i}.{k}"},
            {"type": "tool_use", "id": f"t{i}{k}", "name": "run_python", "input": {"code": "x"}}]})
        msgs.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": f"t{i}{k}", "content": "output " * 100}]})
    msgs.append({"role": "assistant", "content": [{"type": "text", "text": f"answer {i}"}]})
    return msgs


def test_collapse_old_turns_keeps_recent_turns_and_valid_alternation():
    msgs = _turn(1) + _turn(2) + _turn(3)
    out = budget.collapse_old_turns(copy.deepcopy(msgs), keep_turns=1)
    assert len(out) == 2 + 2 + len(_turn(3))
    assert out[:2][1]["content"][0]["text"].startswith("answer 1")
    assert out[-len(_turn(3)):] == _turn(3)
    assert all(a["role"] != b["role"] for a, b in zip(out, out[1:]))
    assert budget.collapse_old_turns(msgs, keep_turns=5) == msgs


def test_collapse_runs_inside_the_agent(make_session, monkeypatch):
    s = make_session()
    s.ingest(SAMPLES / "telco_churn.csv")
    s.messages = _turn(1) + _turn(2)
    monkeypatch.setattr(config, "KEEP_TURNS", 1)
    fake = _patch(monkeypatch, [([_text("ok")], "end_turn", _usage())])
    list(agent.run_turn(s, "what is a z-score in general?"))
    sent = fake.requests[0]["messages"]
    assert not any(isinstance(m["content"], list) and m["content"][0].get("type") == "tool_result"
                   for m in sent[:2])  # old turn's tool traffic is gone


# ---- images ---------------------------------------------------------------------------
def test_figure_block_downscales_to_save_tokens(tmp_path):
    from PIL import Image

    path = tmp_path / "big.png"
    Image.new("RGBA", (2400, 1500), (30, 120, 220, 255)).save(path)
    block = budget.figure_block(path, 768)
    img = Image.open(io.BytesIO(base64.b64decode(block["source"]["data"])))
    assert max(img.size) == 768 and img.mode == "RGB"
    assert budget.figure_block(tmp_path / "missing.png", 768) is None


def test_health_reports_budget_settings():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        b = c.get("/api/health").json()["budget"]
    assert b["preset"] in {"saver", "balanced", "full"} and "session_token_budget" in b
