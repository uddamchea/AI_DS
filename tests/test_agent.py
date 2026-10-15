"""Agent loop test with a scripted fake model client (no network, no API key)."""
import copy
from types import SimpleNamespace as NS

from conftest import SAMPLES

from app import agent


def _text(t):
    return NS(type="text", text=t)


def _tool(id_, code):
    return NS(type="tool_use", id=id_, name="run_python", input={"code": code})


class FakeClient:
    """Replays scripted responses and records every request it receives."""

    def __init__(self, script):
        self.script = list(script)
        self.requests = []
        self.messages = NS(create=self._create)

    def _create(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))  # snapshot: the app keeps mutating its list
        content, stop = self.script.pop(0)
        return NS(content=content, stop_reason=stop)


def _patch(monkeypatch, script):
    fake = FakeClient(script)
    monkeypatch.setattr(agent.anthropic, "Anthropic", lambda **kw: fake)
    return fake


def _content(events):
    """Events without the trailing token-usage report."""
    return [e for e in events if e["type"] != "usage"]


def test_tool_loop_with_self_repair(make_session, monkeypatch):
    session = make_session()
    session.ingest(SAMPLES / "telco_churn.csv")
    fake = _patch(
        monkeypatch,
        [
            ([_text("Let me check."), _tool("t1", "print(df.shapee)")], "tool_use"),  # typo -> error
            ([_tool("t2", "print(df.shape)\ndf['churn'].value_counts().plot.bar()")], "tool_use"),
            ([_text("The table has 2,000 rows (see Fig. 1).")], "end_turn"),
        ],
    )
    events = list(agent.run_turn(session, "how big is this?"))

    steps = [e for e in events if e["type"] == "step"]
    assert [s["ok"] for s in steps] == [False, True]
    assert "AttributeError" in steps[0]["error"] and "(2000, 9)" in steps[1]["stdout"]
    assert [e["n"] for e in events if e["type"] == "figure"] == [1]
    assert _content(events)[-1] == {"type": "text", "text": "The table has 2,000 rows (see Fig. 1)."}
    assert events[-1]["type"] == "usage"

    # The model saw the error and then the figure as an image on its next turns.
    second_request = fake.requests[1]["messages"][-1]["content"][0]
    assert second_request["is_error"] and "AttributeError" in second_request["content"]
    third_request = fake.requests[2]["messages"][-1]["content"][0]
    assert any(b["type"] == "image" for b in third_request["content"])

    # Stored history is valid (alternating roles, every tool_use answered) and image-free.
    roles = [m["role"] for m in session.messages]
    assert roles == ["user", "assistant", "user", "assistant", "user", "assistant"]
    assert "base64" not in str(session.messages)


def test_api_error_leaves_valid_history(make_session, monkeypatch):
    session = make_session()
    session.ingest(SAMPLES / "telco_churn.csv")

    class Boom:
        messages = NS(create=lambda **kw: (_ for _ in ()).throw(agent.anthropic.APIConnectionError(request=None)))

    monkeypatch.setattr(agent.anthropic, "Anthropic", lambda **kw: Boom())
    events = list(agent.run_turn(session, "hello"))
    last = _content(events)[-1]
    assert last["type"] == "error" and "internet" in last["text"]
    assert [m["role"] for m in session.messages] == ["user", "assistant"]


def test_step_budget_forces_a_conclusion(make_session, monkeypatch):
    session = make_session()
    session.ingest(SAMPLES / "telco_churn.csv")
    n = agent.config.MAX_AGENT_STEPS
    script = [([_tool(f"t{i}", "print(1)")], "tool_use") for i in range(n)]
    script.append(([_text("Here is what I found so far.")], "end_turn"))
    fake = _patch(monkeypatch, script)
    events = list(agent.run_turn(session, "keep going forever"))
    assert fake.requests[-1]["tool_choice"] == {"type": "none"}
    assert _content(events)[-1]["text"].startswith("Here is what")
