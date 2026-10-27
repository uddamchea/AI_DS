"""Authoritative-source knowledge library used by the marketing agent.

Public surface:
    search(query)            -> passages from the local IAB/ANA/OpenStax index
    excerpts_for_model(...)  -> the <reference_excerpts> block placed in front of the model
    library_status()         -> what is indexed (for the UI)
    start_sync(...)          -> background crawl of the allowlisted domains
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path

from .. import config
from .index import KnowledgeIndex, Passage, query_terms
from .sources import load_sources, source_for_url
from .sync import SyncManager

_indexes: dict[str, KnowledgeIndex] = {}
_lock = threading.Lock()
sync_manager = SyncManager()


def get_index() -> KnowledgeIndex:
    path = str(Path(config.KNOWLEDGE_DB))
    with _lock:
        if path not in _indexes:
            _indexes[path] = KnowledgeIndex(Path(path))
        return _indexes[path]


def short_name(source_id: str) -> str:
    return next((s.short for s in load_sources() if s.id == source_id), source_id.upper())


def search(query: str, k: int | None = None) -> list[Passage]:
    return get_index().search(query, k=k or config.KNOWLEDGE_PASSAGES)


def passage_dict(p: Passage, query: str = "", width: int = 220) -> dict:
    """UI-friendly view of a passage (short snippet around the first matching word)."""
    low, pos = p.text.lower(), 0
    for t in query_terms(query):
        i = low.find(t[:5])
        if i >= 0:
            pos = max(0, i - width // 3)
            break
    snippet = " ".join(p.text[pos:pos + width].split())
    return {"org": short_name(p.source_id), "source_id": p.source_id, "title": p.title,
            "url": p.url, "page": p.page, "snippet": ("\u2026" if pos else "") + snippet + "\u2026"}


def _neutralise(text: str) -> str:
    """Fetched web text is untrusted: stop it from closing or imitating our wrapper tags."""
    return text.replace("</", "<\u200b/").replace("<reference", "<\u200breference")


def excerpts_for_model(passages: list[Passage], query: str, max_chars: int | None = None) -> str:
    max_chars = max_chars or config.KNOWLEDGE_MAX_CHARS
    status = get_index().status()
    if not passages:
        why = "library_empty" if status["docs"] == 0 else "no_matches"
        note = ("The local IAB/ANA/OpenStax library has not been built yet." if why == "library_empty"
                else "No passage in the local IAB/ANA/OpenStax library matched this query.")
        return (f'<reference_excerpts status="{why}" library_docs="{status["docs"]}">\n{note} Tell the user plainly that '
                "this answer is not grounded in IAB/ANA/OpenStax material, and label anything you add as general knowledge."
                "\n</reference_excerpts>")
    budget = max_chars
    lines = [f'<reference_excerpts query="{_neutralise(query)[:120]}">']
    for i, p in enumerate(passages, start=1):
        head = f'[{i}] {short_name(p.source_id)} - "{_neutralise(p.title)}"' + (f", p. {p.page}" if p.page else "") + f" - {p.url}"
        room = max(200, budget - len(head))
        body = _neutralise(p.text)
        body = body if len(body) <= room else body[:room].rsplit(" ", 1)[0] + " \u2026"
        lines += [head, body, ""]
        budget -= len(head) + len(body)
        if budget < 250:
            break
    lines.append("</reference_excerpts>")
    return "\n".join(lines)


def library_status() -> dict:
    st = get_index().status()
    out = []
    for s in load_sources():
        d = st["sources"].get(s.id, {})
        last = d.get("last_fetched")
        out.append({"id": s.id, "short": s.short, "name": s.name, "domains": list(s.domains), "docs": d.get("docs", 0),
                    "passages": d.get("passages") or 0, "note": s.note,
                    "last_fetched": datetime.fromtimestamp(last, timezone.utc).isoformat(timespec="minutes") if last else None})
    return {"domain": config.DOMAIN, "docs": st["docs"], "skipped": st["skipped"], "sources": out,
            "sync": sync_manager.snapshot()}


def start_sync(*, quick: bool = True, force: bool = False, max_pages: int | None = None, fetcher_factory=None) -> bool:
    return sync_manager.start(get_index(), load_sources(), quick=quick, force=force,
                              max_pages=max_pages or config.KNOWLEDGE_MAX_PAGES,
                              ttl_days=config.KNOWLEDGE_TTL_DAYS, fetcher_factory=fetcher_factory)


__all__ = ["search", "excerpts_for_model", "passage_dict", "library_status", "start_sync", "get_index",
           "sync_manager", "source_for_url", "short_name"]
