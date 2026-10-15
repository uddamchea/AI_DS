"""`uv run python -m app` starts the server on localhost and opens the browser.

    uv run python -m app                 # port 8000 (or DS_PORT)
    uv run python -m app --port 8010     # choose a port
    uv run python -m app --no-browser

If the port is busy: when it is this app already running, just open it; when it is some other
program, use the next free port instead of failing.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import threading
import urllib.request
import webbrowser

import uvicorn

HOST = "127.0.0.1"  # localhost only: the app executes generated code


def port_free(port: int, host: str = HOST) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((host, port))
            return True
        except OSError:
            return False


def is_this_app(port: int, host: str = HOST) -> bool:
    """True when the program on `port` answers like this app's /api/health."""
    try:
        with urllib.request.urlopen(f"http://{host}:{port}/api/health", timeout=1.5) as r:
            data = json.load(r)
        return isinstance(data, dict) and "mode" in data and "max_upload_mb" in data
    except Exception:  # noqa: BLE001 - anything else on that port is "not us"
        return False


def pick_port(start: int, tries: int = 25, host: str = HOST) -> int:
    for p in range(start, start + tries):
        if port_free(p, host):
            return p
    raise SystemExit(f"No free port found between {start} and {start + tries - 1}. Use --port to choose one.")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="python -m app", description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=int(os.getenv("DS_PORT", "8000")))
    ap.add_argument("--no-browser", action="store_true", help="do not open a browser tab")
    args = ap.parse_args(argv)

    port = args.port
    if not port_free(port):
        if is_this_app(port):
            print(f"AI Data Scientist is already running at http://{HOST}:{port}, so I am not starting a second copy.\n"
                  f"To restart it, stop that one first (Ctrl+C in its terminal, or: lsof -ti :{port} | xargs kill).")
            if not args.no_browser:
                webbrowser.open(f"http://{HOST}:{port}")
            return
        new = pick_port(port + 1)
        print(f"Port {port} is in use by another program, so I am using {new} instead.")
        port = new

    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(f"http://{HOST}:{port}")).start()
    uvicorn.run("app.main:app", host=HOST, port=port, log_level="info")


if __name__ == "__main__":
    main()
