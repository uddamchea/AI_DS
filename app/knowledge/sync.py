"""Build and refresh the local library from the authoritative sources.

Quick sync indexes each source's seed pages (and PDFs they link to). A full sync also walks the
sources' sitemaps / feeds. Pages that are thin or login-gated are remembered and not retried
until the TTL expires.
"""
from __future__ import annotations

import hashlib
import html
import re
import threading
import time
from collections import deque
from urllib.parse import urldefrag

from .extract import extract
from .fetcher import Blocked, PoliteFetcher
from .index import KnowledgeIndex
from .sources import Source

_LOC = re.compile(r"<(?:loc|link)>\s*(?:<!\[CDATA\[)?\s*(https?://[^<\]\s]+)", re.I)


def _norm(url: str) -> str:
    return urldefrag(html.unescape(url.strip()))[0]


def discover(src: Source, fetcher: PoliteFetcher, limit: int = 2000, log=lambda m: None) -> list[str]:
    """URLs from the source's sitemap(s) / RSS feed(s), priority pages first."""
    found: list[str] = []
    todo = deque((u, 0) for u in src.discovery)
    seen_maps: set[str] = set()
    while todo and len(found) < limit and len(seen_maps) < 40:
        url, depth = todo.popleft()
        if url in seen_maps:
            continue
        seen_maps.add(url)
        try:
            r = fetcher.get(url)
        except Blocked as e:
            log(f"discovery skipped: {e}")
            continue
        if r.status != 200:
            continue
        for u in map(_norm, _LOC.findall(r.body.decode("utf-8", "replace"))):
            if not src.owns(u):
                continue
            if u.lower().endswith(".xml") and depth < 2:
                todo.append((u, depth + 1))
            else:
                found.append(u)
    uniq = list(dict.fromkeys(found))
    return [u for u in uniq if src.is_priority(u)] + [u for u in uniq if not src.is_priority(u)]


def sync_source(src: Source, index: KnowledgeIndex, fetcher: PoliteFetcher, *, quick: bool = True,
                max_pages: int = 150, ttl_days: float = 30, force: bool = False,
                log=lambda m: None, stop: threading.Event | None = None) -> dict:
    stats = {"indexed": 0, "fresh": 0, "thin": 0, "blocked": 0, "errors": 0}
    queue: deque[str] = deque(_norm(u) for u in src.seeds)
    if not quick:
        queue.extend(discover(src, fetcher, log=log)[: max_pages * 3])
    seeds, seen = set(queue), set()
    attempted = 0
    while queue and attempted < max_pages and not (stop and stop.is_set()):
        url = queue.popleft()
        if url in seen or not src.owns(url):
            continue
        seen.add(url)
        if not force and index.is_fresh(url, ttl_days):
            stats["fresh"] += 1
            queue.extend(l for l in map(_norm, index.links_for(url)) if src.owns(l))  # resume interrupted syncs
            continue
        attempted += 1
        try:
            r = fetcher.get(url)
        except Blocked as e:
            stats["blocked"] += 1
            log(f"{src.short}: skipped ({e})")
            continue
        if r.status != 200:
            stats["errors"] += 1
            index.mark_skipped(url, f"http {r.status}")
            continue
        ex = extract(r.url, r.content_type, r.body)
        if ex is None:
            stats["thin"] += 1
            index.mark_skipped(url, "thin, gated or unreadable")
            continue
        n = index.upsert(url, src.id, ex, hashlib.sha1(r.body).hexdigest())
        stats["indexed"] += 1
        log(f"{src.short}: indexed {ex.title[:70]} ({n} passages)")
        if ex.kind == "html" and (url in seeds or src.is_priority(url)):
            from_seed = url in seeds
            queue.extend(l for l in map(_norm, ex.links[:30]) if src.owns(l) and (from_seed or src.is_priority(l)))
    return stats


class SyncManager:
    """Runs one sync at a time in a background thread and exposes its progress."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.state: dict = {"running": False, "log": [], "stats": {}, "finished_at": None, "error": None}

    def _log(self, msg: str) -> None:
        self.state["log"] = (self.state["log"] + [msg])[-15:]

    def start(self, index: KnowledgeIndex, sources, *, quick=True, force=False, max_pages=150, ttl_days=30,
              fetcher_factory=None) -> bool:
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False
            self._stop.clear()
            self.state = {"running": True, "log": [], "stats": {}, "finished_at": None, "error": None,
                          "started_at": time.time(), "quick": quick}
            self._thread = threading.Thread(target=self._run, daemon=True, args=(
                index, tuple(sources), quick, force, max_pages, ttl_days, fetcher_factory))
            self._thread.start()
            return True

    def _run(self, index, sources, quick, force, max_pages, ttl_days, factory) -> None:
        fetcher = (factory or (lambda s: PoliteFetcher(s)))(sources)
        try:
            for src in sources:
                if self._stop.is_set():
                    break
                self._log(f"{src.short}: starting")
                self.state["stats"][src.id] = sync_source(
                    src, index, fetcher, quick=quick, max_pages=max_pages if not quick else min(max_pages, 25),
                    ttl_days=ttl_days, force=force, log=self._log, stop=self._stop)
        except Exception as e:  # noqa: BLE001
            self.state["error"] = str(e)
        finally:
            fetcher.close()
            self.state.update(running=False, finished_at=time.time())

    def stop(self) -> None:
        self._stop.set()

    def wait(self, timeout: float | None = None) -> None:
        t = self._thread
        if t:
            t.join(timeout)

    def snapshot(self) -> dict:
        return {k: v for k, v in self.state.items()}
