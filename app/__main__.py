"""`uv run python -m app` starts the server on localhost and opens the browser."""
import threading
import webbrowser

import uvicorn

HOST, PORT = "127.0.0.1", 8000  # localhost only: the app executes generated code


def main() -> None:
    threading.Timer(1.2, lambda: webbrowser.open(f"http://{HOST}:{PORT}")).start()
    uvicorn.run("app.main:app", host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
