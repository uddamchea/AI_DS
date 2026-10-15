"""The launcher copes with a busy port instead of crashing."""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app import __main__ as launcher


@pytest.fixture()
def calls(monkeypatch):
    seen = {"run": [], "open": []}
    monkeypatch.setattr(launcher.uvicorn, "run", lambda *a, **kw: seen["run"].append(kw["port"]))
    monkeypatch.setattr(launcher.webbrowser, "open", lambda url: seen["open"].append(url))
    return seen


def _busy_socket():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    return s, s.getsockname()[1]


def _fake_server(body):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def test_free_port_starts_normally(calls):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); free = s.getsockname()[1]; s.close()
    launcher.main(["--port", str(free), "--no-browser"])
    assert calls["run"] == [free]


def test_other_program_on_the_port_moves_to_the_next_free_port(calls, capsys):
    s, port = _busy_socket()
    try:
        launcher.main(["--port", str(port), "--no-browser"])
    finally:
        s.close()
    assert len(calls["run"]) == 1 and calls["run"][0] != port
    assert "in use by another program" in capsys.readouterr().out


def test_already_running_copy_is_reused_not_duplicated(calls, capsys):
    srv, port = _fake_server({"mode": "llm", "max_upload_mb": 200})
    try:
        launcher.main(["--port", str(port)])
    finally:
        srv.shutdown()
    assert calls["run"] == [] and calls["open"] == [f"http://127.0.0.1:{port}"]
    assert "already running" in capsys.readouterr().out


def test_unrelated_web_server_is_not_mistaken_for_the_app(calls):
    srv, port = _fake_server({"hello": "world"})
    try:
        launcher.main(["--port", str(port), "--no-browser"])
    finally:
        srv.shutdown()
    assert len(calls["run"]) == 1 and calls["run"][0] != port
