"""Convert a worker result into the UI events that stream to the browser."""
from __future__ import annotations

from .sessions import Session


def file_url(session: Session, name: str, download: bool = False) -> str:
    url = f"/api/sessions/{session.id}/files/{name}"
    return url + "?download=1" if download else url


def result_events(session: Session, res: dict, code: str, fig_no: int) -> tuple[list[dict], int]:
    """Return (events, updated_figure_counter) for one executed code step."""
    events: list[dict] = [
        {
            "type": "step",
            "code": code,
            "stdout": res.get("stdout", ""),
            "error": res.get("error"),
            "ok": bool(res.get("ok")),
            "duration": res.get("duration"),
            "note": res.get("note"),
        }
    ]
    for table in res.get("tables", []):
        events.append({"type": "table", **table})
    for name in res.get("figures", []):
        fig_no += 1
        events.append({"type": "figure", "n": fig_no, "name": name, "url": file_url(session, name)})
    for name in res.get("files", []):
        events.append({"type": "file", "name": name, "url": file_url(session, name, download=True)})
    return events, fig_no
