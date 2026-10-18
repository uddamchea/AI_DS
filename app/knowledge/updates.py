"""Industry updates: a dated feed of headlines from IAB, ANA and Marketing Dive.

Uses the same polite fetcher as the library (allowlisted hosts, robots.txt, crawl delays). Only the
headline, date, link and a short summary are stored, never full articles.

    uv run python -m app.knowledge updates      # fetch the feeds
"""
from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from .. import config
from .fetcher import Blocked, PoliteFetcher
from .sources import Source

FEEDS = (
    (Source(id="iab", name="IAB", short="IAB", domains=("iab.com",)), "https://www.iab.com/feed/"),
    (Source(id="ana", name="ANA", short="ANA", domains=("ana.net",), min_delay=15.0),
     "https://www.ana.net/static/ana_all_mkc_content.rss"),
    (Source(id="mdive", name="Marketing Dive", short="Marketing Dive", domains=("marketingdive.com",)),
     "https://www.marketingdive.com/feeds/news/"),
)
TOPICS = {
    "privacy": r"privacy|cookie|consent|gdpr|ccpa|tracking|third-party data|signal loss",
    "measurement": r"measure|attribution|viewab|metric|mmm|incrementality|attention",
    "retail media": r"retail media|commerce media",
    "AI": r"\bai\b|artificial intelligence|generative|llm|machine learning",
    "email/SMS": r"\bemail\b|\bsms\b|text messag|telemarket|do not call|tcpa",
    "CTV/video": r"\bctv\b|connected tv|streaming|video",
    "brand": r"\bbrand|creative|campaign",
}
MAX_ITEMS = 300


def _path():
    p = config.KNOWLEDGE_DB.parent / "updates.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _text(el, *names):
    for n in names:
        x = el.find(n)
        if x is not None and (x.text or x.get("href")):
            return (x.text or x.get("href") or "").strip()
    return ""


def _date(s: str) -> str:
    if not s:
        return ""
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return ""
    return d.astimezone(timezone.utc).date().isoformat()


def _summary(raw: str, n: int = 240) -> str:
    t = html.unescape(re.sub(r"<[^>]+>", " ", raw or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0] + "…"


def parse_feed(body: bytes, source: str, owns) -> list[dict]:
    """RSS 2.0 or Atom -> items. Links outside the source's own domain are dropped."""
    root = ET.fromstring(body)
    atom = "{http://www.w3.org/2005/Atom}"
    entries = root.findall(".//item") or root.findall(f".//{atom}entry")
    out = []
    for e in entries:
        title = _text(e, "title", f"{atom}title")
        link = _text(e, "link", f"{atom}link")
        if not title or not link.startswith("https://") or not owns(link):
            continue
        out.append({"source": source, "title": _summary(title, 200), "url": link,
                    "published": _date(_text(e, "pubDate", f"{atom}published", f"{atom}updated")),
                    "summary": _summary(_text(e, "description", f"{atom}summary")),
                    "topics": [t for t, rx in TOPICS.items() if re.search(rx, f"{title} {_text(e, 'description')}", re.I)]})
    return out


def load() -> list[dict]:
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def items(source: str | None = None, topic: str | None = None, limit: int = 100) -> list[dict]:
    out = [i for i in load() if (not source or i["source"] == source) and (not topic or topic in i["topics"])]
    return out[:limit]


def sync(feeds=FEEDS, fetcher_cls=PoliteFetcher, log=print) -> dict:
    have = {i["url"]: i for i in load()}
    stats = {}
    fetcher = fetcher_cls([s for s, _ in feeds])
    try:
        for src, url in feeds:
            try:
                got = fetcher.get(url)
                new = parse_feed(got.body, src.short, src.owns)
                added = sum(1 for i in new if i["url"] not in have)
                for i in new:
                    have[i["url"]] = i
                stats[src.short] = {"items": len(new), "new": added}
            except Blocked as e:
                stats[src.short] = {"skipped": str(e)}
            except Exception as e:  # noqa: BLE001 - one bad feed must not stop the others
                stats[src.short] = {"error": f"{e.__class__.__name__}: {e}"}
            log(f"{src.short}: {stats[src.short]}")
    finally:
        fetcher.close()
    merged = sorted(have.values(), key=lambda i: i.get("published") or "", reverse=True)[:MAX_ITEMS]
    _path().write_text(json.dumps(merged), encoding="utf-8")
    return stats
