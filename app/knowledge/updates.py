"""Industry updates: dated headlines with pictures, from news sources that match the data's industry.

1. detect_industry() guesses the industry from column names, category values and the file name.
   When the guess is weak the page asks the user, who can also type any industry.
2. Each known industry has a set of trade-news RSS feeds (plus general marketing feeds). Any other
   industry the user types is searched on Google News RSS.
3. Pictures come from the feed (media:content, media:thumbnail, enclosure, or an <img> in the
   text); otherwise the article page's og:image is read, only from the feed's own site.

Everything goes through the polite fetcher (robots.txt, crawl delays, https only). Only the headline,
date, link, a short summary and the picture's address are stored, never full articles.

    uv run python -m app.knowledge updates                 # industry: marketing
    uv run python -m app.knowledge updates --industry banking
"""
from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urljoin, urlsplit

from .. import config
from .fetcher import Blocked, PoliteFetcher
from .sources import Source

MARKETING_FEEDS = [
    ("IAB", "https://www.iab.com/feed/"),
    ("ANA", "https://www.ana.net/static/ana_all_mkc_content.rss"),
    ("Marketing Dive", "https://www.marketingdive.com/feeds/news/"),
    ("MarTech", "https://martech.org/feed/"),
]

# id: label, keywords that point to it in the data, and its trade-news feeds
INDUSTRIES: dict[str, dict] = {
    "banking": {"label": "Banking & financial services",
                "keywords": r"bank|deposit|loan|mortgage|credit|balance|housing|default|account|term_?deposit|apr|interest",
                "feeds": [("Banking Dive", "https://www.bankingdive.com/feeds/news/"),
                          ("Payments Dive", "https://www.paymentsdive.com/feeds/news/"),
                          ("The Financial Brand", "https://thefinancialbrand.com/feed/")]},
    "telecom": {"label": "Telecom & subscriptions",
                "keywords": r"telco|telecom|tenure|contract|internet_?service|fiber|dsl|phone|mobile|monthly_?charges|data_?plan|churn",
                "feeds": [("Telecompetitor", "https://www.telecompetitor.com/feed/"),
                          ("CIO Dive", "https://www.ciodive.com/feeds/news/")]},
    "retail": {"label": "Retail & e-commerce",
               "keywords": r"order|sku|product|category|units|unit_?price|discount|store|basket|cart|retail|revenue|sales",
               "feeds": [("Retail Dive", "https://www.retaildive.com/feeds/news/"),
                         ("Modern Retail", "https://www.modernretail.co/feed/"),
                         ("Grocery Dive", "https://www.grocerydive.com/feeds/news/")]},
    "advertising": {"label": "Digital advertising",
                    "keywords": r"impression|click|ctr|cpm|cpc|spend|viewab|campaign|ad_?group|creative|channel|roas",
                    "feeds": [("Adweek", "https://www.adweek.com/feed/"),
                              ("Digiday", "https://digiday.com/feed/")]},
    "healthcare": {"label": "Healthcare",
                   "keywords": r"patient|diagnos|clinic|hospital|treatment|provider|insur|claim|doctor|medic",
                   "feeds": [("Healthcare Dive", "https://www.healthcaredive.com/feeds/news/"),
                             ("Fierce Healthcare", "https://www.fiercehealthcare.com/rss/xml")]},
    "insurance": {"label": "Insurance",
                  "keywords": r"policy|premium|claim|underwrit|insur|coverage|deductible",
                  "feeds": [("Insurance Journal", "https://www.insurancejournal.com/rss/news/")]},
    "travel": {"label": "Travel & hospitality",
               "keywords": r"booking|hotel|flight|travel|stay|room|nights|airline|destination|guest",
               "feeds": [("Skift", "https://skift.com/feed/"), ("Hotel Dive", "https://www.hoteldive.com/feeds/news/")]},
    "saas": {"label": "Software & SaaS",
             "keywords": r"subscription|mrr|arr|seats|trial|plan_?tier|saas|license|user_?id|login|feature",
             "feeds": [("CIO Dive", "https://www.ciodive.com/feeds/news/"), ("TechCrunch", "https://techcrunch.com/feed/")]},
    "education": {"label": "Education",
                  "keywords": r"student|enrol|course|school|grade|tuition|campus|semester",
                  "feeds": [("Higher Ed Dive", "https://www.highereddive.com/feeds/news/"),
                            ("K-12 Dive", "https://www.k12dive.com/feeds/news/")]},
    "food": {"label": "Food, beverage & restaurants",
             "keywords": r"restaurant|menu|dish|food|beverage|drink|meal|order_?type|delivery",
             "feeds": [("Restaurant Dive", "https://www.restaurantdive.com/feeds/news/"),
                       ("Food Dive", "https://www.fooddive.com/feeds/news/")]},
}
TOPICS = {
    "privacy": r"privacy|cookie|consent|gdpr|ccpa|tracking|third-party data|signal loss",
    "measurement": r"measure|attribution|viewab|metric|mmm|incrementality|attention",
    "AI": r"\bai\b|artificial intelligence|generative|llm|machine learning",
    "customer": r"customer|loyalty|retention|churn|personali[sz]",
    "regulation": r"regulat|rule|law|compliance|fine|ftc|cfpb|fcc",
    "email/SMS": r"\bemail\b|\bsms\b|text messag|telemarket|do not call|tcpa",
}
MAX_ITEMS = 400
MAX_OG_LOOKUPS = 12          # article pages opened per sync to find a picture
MIN_SCORE, MIN_MARGIN = 3, 1.5


# ---------------------------------------------------------------- industry detection

def detect_industry(columns: list[str], values: list[str] | None = None, filename: str = "") -> dict:
    """Score each industry by keyword hits in column names (x2), category values and the file name (x2)."""
    names = " ".join(columns).lower()
    vals = " ".join(values or []).lower()
    fname = filename.lower()
    scores = {}
    evidence = {}
    for iid, ind in INDUSTRIES.items():
        rx = re.compile(ind["keywords"])
        hits_c = [c for c in columns if rx.search(c.lower())]
        hits_v = sorted({m.group(0) for m in rx.finditer(vals)})
        s = 2 * len(hits_c) + min(len(hits_v), 3) + (2 if rx.search(fname) else 0)
        scores[iid], evidence[iid] = s, hits_c[:5] + hits_v[:3]
    ranked = sorted(scores, key=lambda k: -scores[k])
    best, second = ranked[0], ranked[1]
    confident = scores[best] >= MIN_SCORE and scores[best] >= MIN_MARGIN * max(scores[second], 1)
    return {"id": best if scores[best] else None, "label": INDUSTRIES[best]["label"] if scores[best] else None,
            "confident": bool(confident), "evidence": evidence[best],
            "alternatives": [{"id": k, "label": INDUSTRIES[k]["label"], "score": scores[k]} for k in ranked[:3] if scores[k]]}


def industries() -> list[dict]:
    return [{"id": k, "label": v["label"]} for k, v in INDUSTRIES.items()]


def resolve(industry: str) -> tuple[str, str, list[tuple[str, str]]]:
    """(id, label, feeds) for a known id, a label, or free text. Free text uses a Google News search."""
    t = (industry or "").strip()
    low = t.lower()
    for iid, ind in INDUSTRIES.items():
        if low in (iid, ind["label"].lower()) or (low and re.fullmatch(ind["keywords"], low)):
            return iid, ind["label"], ind["feeds"] + MARKETING_FEEDS[:2]
    if not t or low == "marketing":
        return "marketing", "Marketing", list(MARKETING_FEEDS)
    q = quote_plus(f"{t} marketing customers")
    custom = "custom:" + re.sub(r"[^a-z0-9]+", "-", low).strip("-")[:40]
    return custom, t, [("Google News", f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en")] + MARKETING_FEEDS[2:3]


# ---------------------------------------------------------------- feed parsing

NS = {"media": "http://search.yahoo.com/mrss/", "content": "http://purl.org/rss/1.0/modules/content/",
      "atom": "http://www.w3.org/2005/Atom"}


def _path():
    p = config.KNOWLEDGE_DB.parent / "updates.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _text(el, *names):
    for n in names:
        x = el.find(n, NS)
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
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).date().isoformat()


def _summary(raw: str, n: int = 240) -> str:
    t = html.unescape(re.sub(r"<[^>]+>", " ", raw or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0] + "…"


def _safe_img(url: str, base: str) -> str:
    if not url:
        return ""
    u = urljoin(base, html.unescape(url.strip()))
    return u if u.startswith("https://") and not re.search(r"\.(svg)(\?|$)|pixel|spacer|1x1|feedburner", u, re.I) else ""


def _image(e, link: str) -> str:
    for tag in ("media:content", "media:thumbnail"):
        for x in e.findall(tag, NS):
            if x.get("url") and (x.get("medium") in (None, "image") or re.search(r"\.(jpe?g|png|webp|gif)", x.get("url"), re.I)):
                img = _safe_img(x.get("url"), link)
                if img:
                    return img
    for x in e.findall("enclosure"):
        if (x.get("type") or "").startswith("image") and x.get("url"):
            img = _safe_img(x.get("url"), link)
            if img:
                return img
    body = _text(e, "content:encoded", "description", "atom:content", "atom:summary")
    m = re.search(r"<img[^>]+src=[\"']([^\"']+)", html.unescape(body or ""), re.I)
    return _safe_img(m.group(1), link) if m else ""


def parse_feed(body: bytes, source: str, owns, industry: str = "marketing") -> list[dict]:
    """RSS 2.0 or Atom -> items. Links outside the feed's own site (or Google News) are dropped."""
    root = ET.fromstring(body)
    entries = root.findall(".//item") or root.findall(".//atom:entry", NS)
    out = []
    for e in entries:
        title = _text(e, "title", "atom:title")
        link = _text(e, "link", "atom:link")
        if not title or not link.startswith("https://") or not owns(link):
            continue
        desc = _text(e, "description", "atom:summary", "content:encoded")
        src_name = _text(e, "source") or source   # Google News names the publisher here
        if source == "Google News":
            title = re.sub(r"\s+-\s+[^-]+$", "", title)   # "Headline - Publisher"
        out.append({"source": src_name, "via": source, "title": _summary(title, 200), "url": link,
                    "published": _date(_text(e, "pubDate", "atom:published", "atom:updated")),
                    "summary": _summary(desc), "image": _image(e, link), "industry": industry,
                    "topics": [t for t, rx in TOPICS.items() if re.search(rx, f"{title} {desc}", re.I)]})
    return out


def og_image(page: bytes, url: str) -> str:
    head = page[:200_000].decode("utf-8", "replace")
    for prop in ("og:image", "twitter:image", "og:image:url"):
        m = (re.search(rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]*content=["\']([^"\']+)', head, re.I)
             or re.search(rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]*(?:property|name)=["\']{re.escape(prop)}["\']', head, re.I))
        if m:
            img = _safe_img(m.group(1), url)
            if img:
                return img
    return ""


# ---------------------------------------------------------------- storage and sync

def load() -> list[dict]:
    try:
        return json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def items(source: str | None = None, topic: str | None = None, limit: int = 100, industry: str | None = None) -> list[dict]:
    out = [i for i in load() if (not source or i["source"] == source) and (not topic or topic in i["topics"])
           and (not industry or i.get("industry", "marketing") == industry)]
    return out[:limit]


def _source_for(name: str, url: str) -> Source:
    host = (urlsplit(url).hostname or "").lower()
    domain = host[4:] if host.startswith("www.") else host
    delay = 15.0 if domain.endswith("ana.net") else 2.0
    return Source(id=re.sub(r"[^a-z0-9]", "", name.lower())[:20] or "src", name=name, short=name,
                  domains=(domain,), min_delay=delay)


def sync(industry: str = "marketing", fetcher_cls=PoliteFetcher, log=print) -> dict:
    iid, label, feeds = resolve(industry)
    have = {i["url"]: i for i in load()}
    sources = [(_source_for(n, u), u) for n, u in feeds]
    stats: dict = {"industry": {"id": iid, "label": label}, "feeds": {}}
    fetcher = fetcher_cls([s for s, _ in sources])
    fresh: list[dict] = []
    try:
        for src, url in sources:
            try:
                got = fetcher.get(url)
                new = parse_feed(got.body, src.short, src.owns, iid)
                added = [i for i in new if i["url"] not in have or not have[i["url"]].get("image")]
                for i in new:
                    old = have.get(i["url"])
                    if old and old.get("image") and not i["image"]:
                        i["image"] = old["image"]
                    have[i["url"]] = i
                fresh += added
                stats["feeds"][src.short] = {"items": len(new), "new": len(added)}
            except Blocked as e:
                stats["feeds"][src.short] = {"skipped": str(e)}
            except Exception as e:  # noqa: BLE001 - one bad feed must not stop the others
                stats["feeds"][src.short] = {"error": f"{e.__class__.__name__}: {e}"}
            log(f"{src.short}: {stats['feeds'][src.short]}")
        # pictures for the newest items that came without one, read from the article's own site
        looked = 0
        for i in sorted(fresh, key=lambda i: i.get("published") or "", reverse=True):
            if looked >= MAX_OG_LOOKUPS:
                break
            if i["image"] or i["via"] == "Google News":
                continue
            looked += 1
            try:
                i["image"] = og_image(fetcher.get(i["url"]).body, i["url"])
            except Exception:  # noqa: BLE001 - a missing picture is fine
                pass
        stats["pictures"] = sum(1 for i in have.values() if i.get("industry") == iid and i.get("image"))
    finally:
        fetcher.close()
    merged = sorted(have.values(), key=lambda i: i.get("published") or "", reverse=True)[:MAX_ITEMS]
    _path().write_text(json.dumps(merged), encoding="utf-8")
    return stats
