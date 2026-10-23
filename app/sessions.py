"""Chat sessions: uploaded datasets, conversation history and the Python worker.

State is kept in memory and mirrored to <workspace>/sessions/<id>/state.json so a browser
refresh (or a server restart) can resume where the user left off.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import uuid
from pathlib import Path

from .budget import Usage
from .config import WORKSPACE
from .executor import PythonWorker
from .loaders import read_tables, safe_name
from .profiler import profile_dataframe, suggest_questions

SESSIONS_DIR = WORKSPACE / "sessions"
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
SID_RE = re.compile(r"^[a-f0-9]{12}$")


class Session:
    def __init__(self, sid: str):
        self.id = sid
        self.dir = SESSIONS_DIR / sid
        (self.dir / "uploads").mkdir(parents=True, exist_ok=True)
        (self.dir / "outputs").mkdir(parents=True, exist_ok=True)
        self.datasets: list[dict] = []   # {name, filename, pkl, profile}
        self.messages: list[dict] = []   # LLM conversation (plain dicts)
        self.transcript: list[dict] = [] # what the UI shows
        self.usage = Usage()             # model tokens used so far (see budget.py)
        self.worker = PythonWorker(self.dir)
        self.turn_lock = threading.Lock()

    # ---- persistence -------------------------------------------------------
    @property
    def state_path(self) -> Path:
        return self.dir / "state.json"

    def save(self) -> None:
        state = {"datasets": self.datasets, "messages": self.messages, "transcript": self.transcript,
                 "usage": self.usage.to_dict()}
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, default=str), encoding="utf-8")
        tmp.replace(self.state_path)

    @classmethod
    def load(cls, sid: str) -> "Session | None":
        path = SESSIONS_DIR / sid / "state.json"
        if not path.exists():
            return None
        state = json.loads(path.read_text(encoding="utf-8"))
        s = cls(sid)
        s.datasets = [d for d in state.get("datasets", []) if Path(d["pkl"]).exists()]
        s.messages = state.get("messages", [])
        s.transcript = state.get("transcript", [])
        s.usage = Usage.from_dict(state.get("usage"))
        for d in s.datasets:
            s.worker.register(d["name"], d["pkl"])
        return s

    # ---- data --------------------------------------------------------------
    def ingest(self, path: Path) -> list[dict]:
        """Parse an uploaded file, profile it and load it into the worker namespace."""
        added = []
        taken = {d["name"] for d in self.datasets} | {"combined"}
        for table_name, frame in read_tables(path):
            name = safe_name(table_name, taken)
            taken.add(name)
            pkl = self.dir / "uploads" / f"{name}.pkl"
            from .cleaning import fill_missing, summary
            try:
                frame, cleaning = fill_missing(frame)
            except Exception:  # noqa: BLE001 - an upload must never fail because of cleaning
                cleaning = []
            frame.to_pickle(pkl)
            profile = profile_dataframe(frame, name)
            profile["filename"] = path.name
            if cleaning:
                profile["cleaning"] = summary(cleaning)   # the AI sees what was filled or removed
            record = {"name": name, "filename": path.name, "pkl": str(pkl), "profile": profile, "cleaning": cleaning}
            self.datasets.append(record)
            self.worker.register(name, str(pkl))
            added.append(record)
        self.save()
        return added

    def set_combined(self, frame, model: dict | None) -> dict | None:
        """Replace the joined 'combined' table built from the related uploads (None removes it)."""
        self.datasets = [d for d in self.datasets if not d.get("combined")]
        if model is None:
            self.save()
            return None
        pkl = self.dir / "uploads" / "combined.pkl"
        frame.to_pickle(pkl)
        profile = profile_dataframe(frame, "combined")
        profile["filename"] = "combined"
        record = {"name": "combined", "filename": "combined (all related files)", "pkl": str(pkl), "profile": profile,
                  "combined": True, "model": model}
        self.datasets.append(record)
        self.worker.register("combined", str(pkl))   # registered last, so `df` is the combined table in Ask
        self.save()
        return record

    def remove_dataset(self, name: str) -> dict | None:
        """Forget an uploaded table: its file, cached facts, the Python variable and its date range."""
        rec = next((d for d in self.datasets if d["name"] == name), None)
        if rec is None:
            return None
        self.datasets = [d for d in self.datasets if d is not rec]
        Path(rec["pkl"]).unlink(missing_ok=True)
        for p in self.dir.glob(f"facts_{name}*.json"):
            p.unlink(missing_ok=True)
        self.worker.unregister(name)
        ranges = getattr(self, "date_ranges", None) or {}
        ranges.pop(name, None)
        getattr(self, "models", {}).pop(name, None)
        self.save()
        return rec

    def clear_chat(self) -> None:
        self.messages, self.transcript = [], []
        self.history_id = None   # the next conversation is a new history item
        self.save()

    def figure_count(self) -> int:
        return sum(
            1 for t in self.transcript for e in t.get("events", []) if e.get("type") == "figure"
        )

    def close(self) -> None:
        self.worker.kill()

    # ---- API views ---------------------------------------------------------
    def public_datasets(self) -> list[dict]:
        out = []
        for d in self.datasets:
            p = d["profile"]
            out.append(
                {
                    "name": d["name"],
                    "filename": d["filename"],
                    "rows": p["rows"],
                    "cols": p["cols"],
                    "missing_cells": p["missing_cells"],
                    "duplicates": p["duplicates"],
                    "columns": p["columns"],
                    "suggestions": suggest_questions(p),
                    "combined": bool(d.get("combined")),
                    "model": d.get("model"),
                }
            )
        return out


class SessionManager:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self) -> Session:
        with self._lock:
            sid = uuid.uuid4().hex[:12]
            s = Session(sid)
            s.save()
            self._sessions[sid] = s
            return s

    def get(self, sid: str) -> Session | None:
        if not SID_RE.match(sid or ""):
            return None
        with self._lock:
            s = self._sessions.get(sid)
            if s is None:
                s = Session.load(sid)
                if s is not None:
                    self._sessions[sid] = s
            return s

    def delete(self, sid: str) -> bool:
        """Close a session's worker and remove its files (uploads, charts, history)."""
        if not SID_RE.match(sid or ""):
            return False
        with self._lock:
            s = self._sessions.pop(sid, None)
        if s is not None:
            s.close()
        existed = s is not None or (SESSIONS_DIR / sid).exists()
        shutil.rmtree(SESSIONS_DIR / sid, ignore_errors=True)
        return existed

    def purge_all(self) -> None:
        """Forget every session. Called at startup/shutdown so each run starts clean."""
        with self._lock:
            live, self._sessions = list(self._sessions.values()), {}
        for s in live:
            s.close()
        for d in SESSIONS_DIR.iterdir():
            if d.is_dir() and SID_RE.match(d.name):
                shutil.rmtree(d, ignore_errors=True)

    def shutdown(self) -> None:
        self.purge_all()


manager = SessionManager()
