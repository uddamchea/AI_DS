"""Local full-text index (SQLite FTS5) of the passages fetched from the authoritative sources."""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from .extract import Extracted, chunk

STOP = set("""a an and are as at be by can do does for from has have how i if in into is it its of on or our
should than that the their them then there these this those to was we were what when where which who why will
with would you your my me us about vs versus between using use show tell give calculate compute define
definition mean means meaning explain much many calculated calculate calculation formula formulas equation equations
work works measured per via""".split())

# Short forms -> the phrases the standards documents actually use. Used only to find passages.
ACRONYMS = {
    "cpm": ["cost per mille", "cost per thousand impressions"],
    "vcpm": ["viewable cpm", "cost per thousand viewable impressions"],
    "ctr": ["click-through rate", "click through rate"],
    "cpc": ["cost per click"],
    "cpa": ["cost per acquisition", "cost per action"],
    "cpl": ["cost per lead"],
    "cpv": ["cost per view", "cost per completed view"],
    "vtr": ["view-through rate"],
    "cac": ["customer acquisition cost"],
    "ltv": ["lifetime value"], "clv": ["customer lifetime value"],
    "roas": ["return on ad spend"],
    "roi": ["return on investment"],
    "mmm": ["marketing mix modeling", "media mix modeling"],
    "mta": ["multi-touch attribution"],
    "ivt": ["invalid traffic"],
    "mrc": ["media rating council"],
    "grp": ["gross rating points"],
    "ctv": ["connected tv"], "ott": ["over-the-top"],
    "dsp": ["demand-side platform"], "ssp": ["supply-side platform"],
    "aov": ["average order value"],
    "kpi": ["key performance indicator"],
    "viewability": ["viewable impression"],
    "incrementality": ["incremental lift", "lift study"],
}
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-']*")


@dataclass
class Passage:
    text: str
    title: str
    url: str
    source_id: str
    page: int | None
    score: float
    kind: str = "html"


def query_terms(query: str) -> list[str]:
    seen, out = set(), []
    for w in _WORD.findall(query.lower()):
        w = w.strip("-'")
        if len(w) >= 2 and w not in STOP and w not in seen:
            seen.add(w)
            out.append(w)
    return out


def build_match(terms: list[str]) -> str:
    parts = []
    for t in terms[:12]:
        parts.append('"%s"' % t.replace('"', ""))
        for phrase in ACRONYMS.get(t, []):
            parts.append('"%s"' % phrase.replace('"', ""))
    return " OR ".join(parts)


def _stem(w: str) -> str:
    return w[:5]


def _alternatives(term: str) -> set[str]:
    """Stems that count as a hit for `term`: itself plus the words of its spelled-out forms."""
    alts = {_stem(term)}
    for phrase in ACRONYMS.get(term, []):
        alts |= {_stem(w) for w in _WORD.findall(phrase) if w not in STOP}
    return alts


class KnowledgeIndex:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(self.path, check_same_thread=False)
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS docs(
                url TEXT PRIMARY KEY, source_id TEXT, title TEXT, kind TEXT,
                fetched_at REAL, content_hash TEXT, n_passages INTEGER, links TEXT DEFAULT '[]');
            CREATE TABLE IF NOT EXISTS skipped(url TEXT PRIMARY KEY, reason TEXT, fetched_at REAL);
            CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(
                text, title, url UNINDEXED, source_id UNINDEXED, page UNINDEXED, kind UNINDEXED,
                tokenize = 'porter unicode61');
        """)

    # ---- writing -----------------------------------------------------------------
    def is_fresh(self, url: str, ttl_days: float) -> bool:
        cutoff = time.time() - ttl_days * 86400
        with self._lock:
            for table in ("docs", "skipped"):
                row = self._db.execute(f"SELECT fetched_at FROM {table} WHERE url=?", (url,)).fetchone()
                if row and row[0] >= cutoff:
                    return True
        return False

    def upsert(self, url: str, source_id: str, ex: Extracted, content_hash: str = "") -> int:
        rows = [(c, ex.title, url, source_id, page, ex.kind) for page, text in ex.pages for c in chunk(text)]
        with self._lock, self._db:
            self._db.execute("DELETE FROM passages WHERE url=?", (url,))
            self._db.executemany("INSERT INTO passages(text,title,url,source_id,page,kind) VALUES (?,?,?,?,?,?)", rows)
            self._db.execute("DELETE FROM skipped WHERE url=?", (url,))
            self._db.execute("INSERT OR REPLACE INTO docs VALUES (?,?,?,?,?,?,?,?)",
                             (url, source_id, ex.title, ex.kind, time.time(), content_hash, len(rows),
                              json.dumps(ex.links[:30])))
        return len(rows)

    def links_for(self, url: str) -> list[str]:
        """PDF links remembered from the last fetch of an HTML page (so fresh pages still lead somewhere)."""
        with self._lock:
            row = self._db.execute("SELECT links FROM docs WHERE url=?", (url,)).fetchone()
        return json.loads(row[0]) if row and row[0] else []

    def mark_skipped(self, url: str, reason: str) -> None:
        with self._lock, self._db:
            self._db.execute("INSERT OR REPLACE INTO skipped VALUES (?,?,?)", (url, reason, time.time()))

    def clear(self, source_id: str | None = None) -> None:
        with self._lock, self._db:
            if source_id:
                self._db.execute("DELETE FROM passages WHERE source_id=?", (source_id,))
                self._db.execute("DELETE FROM docs WHERE source_id=?", (source_id,))
            else:
                for t in ("passages", "docs", "skipped"):
                    self._db.execute(f"DELETE FROM {t}")

    # ---- reading -----------------------------------------------------------------
    def search(self, query: str, k: int = 4, source_ids: list[str] | None = None, max_per_doc: int = 2) -> list[Passage]:
        """Best passages for `query`, balanced across sources so each authority is represented."""
        terms = query_terms(query)
        if not terms:
            return []
        sql = ("SELECT text,title,url,source_id,page,kind,bm25(passages,1.0,2.0) AS s FROM passages "
               "WHERE passages MATCH ? ")
        args: list = [build_match(terms)]
        if source_ids:
            sql += "AND source_id IN (%s) " % ",".join("?" * len(source_ids))
            args += source_ids
        sql += "ORDER BY s LIMIT ?"
        args.append(max(60, k * 15))
        with self._lock:
            rows = self._db.execute(sql, args).fetchall()

        need = min(2, len(terms))  # a passage must match at least this many distinct query words
        alts = [_alternatives(t) for t in terms]
        by_source: dict[str, list[Passage]] = {}
        weak: dict[str, Passage] = {}       # best partial match per source (fewer than `need` query words)
        per_doc: dict[str, int] = {}
        for text, title, url, sid, page, kind, score in rows:
            low = text.lower() + " " + title.lower()
            hits = sum(1 for group in alts if any(a in low for a in group))
            if hits < need:
                if hits >= 1:
                    weak.setdefault(sid, Passage(text, title, url, sid, page, -score, kind))
                continue
            if per_doc.get(url, 0) >= max_per_doc:
                continue
            per_doc[url] = per_doc.get(url, 0) + 1
            by_source.setdefault(sid, []).append(Passage(text, title, url, sid, page, -score, kind))
        out: list[Passage] = []
        queues = [by_source[s] for s in sorted(by_source, key=lambda s: -by_source[s][0].score)]
        while len(out) < k and any(queues):          # round-robin: best of each source in turn
            for q in queues:
                if q and len(out) < k:
                    out.append(q.pop(0))
        # Both authorities should be consulted: a source with only a partial match still gets its best
        # passage in (replacing a second passage from a source that is already represented).
        for sid, passage in sorted(weak.items(), key=lambda kv: -kv[1].score):
            if any(p.source_id == sid for p in out):
                continue
            if len(out) < k:
                out.append(passage)
                continue
            dup = [i for i, p in enumerate(out) if sum(q.source_id == p.source_id for q in out) > 1]
            if dup:
                out[dup[-1]] = passage
        return out

    def status(self) -> dict:
        with self._lock:
            per = {sid: {"docs": n, "passages": p, "last_fetched": last} for sid, n, p, last in self._db.execute(
                "SELECT source_id, COUNT(*), SUM(n_passages), MAX(fetched_at) FROM docs GROUP BY source_id")}
            skipped = self._db.execute("SELECT COUNT(*) FROM skipped").fetchone()[0]
        return {"sources": per, "skipped": skipped, "docs": sum(v["docs"] for v in per.values())}

    def close(self) -> None:
        with self._lock:
            self._db.close()
