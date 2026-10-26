"""Saved chats, briefings and plans on the user's computer (no accounts). Data files are never kept."""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path

from . import config

ENABLED = os.getenv("DS_HISTORY", "on").lower() != "off"
MAX_ITEMS = int(os.getenv("DS_HISTORY_MAX", "200"))
KINDS = {"chat", "briefing", "plan"}


def _dir() -> Path:
    d = config.WORKSPACE / "history"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _path(item_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{12}", item_id or ""):
        raise KeyError(item_id)
    return _dir() / f"{item_id}.json"


def save(kind: str, title: str, body: dict, dataset: dict | None = None, item_id: str | None = None) -> dict | None:
    if not ENABLED:
        return None
    if kind not in KINDS:
        raise ValueError(kind)
    item = {"id": item_id or uuid.uuid4().hex[:12], "kind": kind, "title": (title or kind).strip()[:120],
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"), "dataset": dataset or {}, **body}
    _path(item["id"]).write_text(json.dumps(item, default=str), encoding="utf-8")
    _trim()
    return item


def files_dir(item_id: str) -> Path:
    """Charts and exports a saved chat refers to: copied here so they outlive the session."""
    return _path(item_id).with_name(f"{item_id}_files")


def keep_files(item_id: str, transcript: list, session_id: str, outputs: Path) -> list:
    """Copy every chart/file the transcript points at into the item's own folder and repoint the links,
    so an old chat still shows its charts after the browser tab (and the session) is gone."""
    import shutil

    prefix = f"/api/sessions/{session_id}/files/"
    dest = files_dir(item_id)

    def fix(o):
        if isinstance(o, dict):
            return {k: fix(v) for k, v in o.items()}
        if isinstance(o, list):
            return [fix(v) for v in o]
        if isinstance(o, str) and o.startswith(prefix):
            name, _, query = o[len(prefix):].partition("?")
            src = outputs / name
            if re.fullmatch(r"[\w.-]{1,200}", name) and src.is_file():
                dest.mkdir(parents=True, exist_ok=True)
                if not (dest / name).exists():
                    shutil.copy2(src, dest / name)
                return f"/api/history/{item_id}/files/{name}" + (f"?{query}" if query else "")
        return o

    return fix(transcript)


def _remove_files(p: Path) -> None:
    import shutil
    shutil.rmtree(p.with_name(p.stem + "_files"), ignore_errors=True)


def _all() -> list[Path]:
    return sorted(_dir().glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)


def _trim() -> None:
    for p in _all()[MAX_ITEMS:]:
        p.unlink(missing_ok=True)
        _remove_files(p)


def list_items(limit: int = 20) -> list[dict]:
    out = []
    for p in _all()[:limit]:
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({k: d.get(k) for k in ("id", "kind", "title", "created", "dataset")})
    return out


def get(item_id: str) -> dict:
    p = _path(item_id)
    if not p.exists():
        raise KeyError(item_id)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError:
        raise KeyError(item_id) from None


def delete(item_id: str) -> bool:
    p = _path(item_id)
    existed = p.exists()
    p.unlink(missing_ok=True)
    _remove_files(p)
    return existed


def clear() -> int:
    n = 0
    for p in _all():
        p.unlink(missing_ok=True)
        _remove_files(p)
        n += 1
    return n
