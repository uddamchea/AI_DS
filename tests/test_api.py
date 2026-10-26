"""End-to-end HTTP tests: upload a file, ask a question, fetch the chart."""
import json
import shutil

import pytest
from conftest import SAMPLES
from fastapi.testclient import TestClient

from app import config
from app.main import app
from app.sessions import SESSIONS_DIR


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")  # force the offline engine
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def sid(client):
    sid = client.post("/api/sessions").json()["session_id"]
    yield sid
    s = client.app  # noqa: F841
    from app.sessions import manager

    sess = manager.get(sid)
    if sess:
        sess.close()
    shutil.rmtree(SESSIONS_DIR / sid, ignore_errors=True)


def _chat(client, sid, message):
    with client.stream("POST", f"/api/sessions/{sid}/chat", json={"message": message}) as r:
        assert r.status_code == 200
        return [json.loads(line) for line in r.iter_lines() if line]


def test_health(client):
    h = client.get("/api/health").json()
    assert h["mode"] == "offline" and ".csv" in h["extensions"]


def test_upload_chat_and_fetch_figure(client, sid):
    with open(SAMPLES / "retail_sales.csv", "rb") as f:
        r = client.post(f"/api/sessions/{sid}/upload", files=[("files", ("retail_sales.csv", f, "text/csv"))])
    assert r.status_code == 200
    ds = r.json()["datasets"][0]
    assert ds["rows"] == 1500 and ds["suggestions"]

    events = _chat(client, sid, "show the revenue trend over time")
    assert events[-1]["type"] == "done"
    fig = next(e for e in events if e["type"] == "figure")
    img = client.get(fig["url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/png"
    assert img.content[:8] == b"\x89PNG\r\n\x1a\n"

    # Within a session the server keeps datasets and the transcript.
    state = client.get(f"/api/sessions/{sid}").json()
    assert state["datasets"][0]["name"] == "retail_sales"
    roles = [t["role"] for t in state["transcript"]]
    assert roles == ["system", "user", "assistant"]


def test_rejects_bad_uploads(client, sid):
    r = client.post(f"/api/sessions/{sid}/upload", files=[("files", ("evil.exe", b"MZ", "application/octet-stream"))])
    assert r.status_code == 400 and "unsupported" in r.json()["detail"]
    r = client.post(f"/api/sessions/{sid}/upload", files=[("files", ("empty.csv", b"", "text/csv"))])
    assert r.status_code == 400


def test_session_ids_cannot_traverse_paths(client):
    assert client.get("/api/sessions/..%2F..%2Fetc").status_code == 404
    assert client.get("/api/sessions/aaaaaaaaaaaa/files/x.png").status_code == 404


def test_chat_without_data_gives_guidance(client, sid):
    events = _chat(client, sid, "hello")
    assert "Upload a dataset" in next(e for e in events if e["type"] == "text")["text"]


def test_closing_a_session_deletes_its_data(client):
    sid = client.post("/api/sessions").json()["session_id"]
    with open(SAMPLES / "retail_sales.csv", "rb") as f:
        client.post(f"/api/sessions/{sid}/upload", files=[("files", ("retail_sales.csv", f, "text/csv"))])
    assert client.get(f"/api/sessions/{sid}").json()["datasets"]
    assert client.post(f"/api/sessions/{sid}/close").status_code == 200  # what sendBeacon sends
    assert client.get(f"/api/sessions/{sid}").status_code == 404
    assert client.delete(f"/api/sessions/{sid}").status_code == 200  # idempotent


def test_server_start_purges_old_sessions(client):
    from app.main import app
    from fastapi.testclient import TestClient
    sid = client.post("/api/sessions").json()["session_id"]
    with TestClient(app) as fresh:  # entering the context runs the startup hook
        assert fresh.get(f"/api/sessions/{sid}").status_code == 404


def test_analyst_settings_api_get_put_reset(client):
    r = client.get("/api/analyst").json()
    assert r["values"]["cv_folds"] == 5 and any(g["group"] == "Data partition" for g in r["schema"])
    assert client.put("/api/analyst", json={"cv_folds": 7, "test_pct": 999}).json()["values"]["test_pct"] == 50
    assert client.get("/api/analyst").json()["values"]["cv_folds"] == 7
    assert client.delete("/api/analyst").json()["values"]["cv_folds"] == 5


def test_saved_chat_keeps_its_charts_after_the_session_is_gone(client, tmp_path, monkeypatch):
    from app import config, history
    monkeypatch.setattr(config, "WORKSPACE", tmp_path)
    out = tmp_path / "outputs"
    out.mkdir()
    (out / "fig_1.png").write_bytes(b"\x89PNG fake")
    tr = [{"role": "assistant", "events": [{"type": "figure", "url": "/api/sessions/abc/files/fig_1.png"},
                                           {"type": "file", "url": "/api/sessions/abc/files/fig_1.png?download=1"}]}]
    kept = history.keep_files("0123456789ab", tr, "abc", out)
    ev = kept[0]["events"]
    assert ev[0]["url"] == "/api/history/0123456789ab/files/fig_1.png" and ev[1]["url"].endswith("?download=1")
    (out / "fig_1.png").unlink()                       # the session is gone
    r = client.get(ev[0]["url"])
    assert r.status_code == 200 and r.content == b"\x89PNG fake"
    assert client.get("/api/history/0123456789ab/files/..%2Fx").status_code == 404
