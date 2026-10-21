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
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urljoin, urlsplit

from .. import config
from .fetcher import Blocked, PoliteFetcher
from .sources import Source

MARKETING_FEEDS = [   # ANA is left out: it asks for 15 s between requests (it stays in the reference library)
    ("Marketing Dive", "https://www.marketingdive.com/feeds/news/"),
    ("MarTech", "https://martech.org/feed/"),
    ("IAB", "https://www.iab.com/feed/"),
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
STOP = set("""a an and are as at be but by can for from has have how in into is it its more new news not of on or
our over says say than that the their this to up us was we what when who why will with you your after about
amid across could may might most now out top week year years report reports update updates first just still
ways way make makes made get gets inside here heres via""".split())
GENERIC_TAGS = {"news", "uncategorized", "featured", "top stories", "latest", "articles", "blog", "home"}
MAX_ITEMS = 400
MAX_TOPICS = 10

# Themes by meaning: an article belongs to a theme when its headline, summary or categories use any of
# the theme's terms. General themes apply to every industry; each industry adds its own.
THEMES_COMMON = {
    "AI & automation": r"\bai\b|artificial intelligence|generative|genai|chatgpt|openai|llm|machine learning|automat|agentic|copilot",
    "Privacy & data": r"privacy|cookie|consent|gdpr|ccpa|first-party|third-party data|data clean room|tracking|identity|signal loss",
    "Regulation & legal": r"regulat|lawsuit|antitrust|\bftc\b|\bcfpb\b|\bfcc\b|\bsec\b|court|fine[sd]?\b|ban\b|legislat|compliance|policy",
    "Deals & funding": r"acqui|merger|\bm&a\b|buys|bought|funding|raises \$|investment|ipo\b|stake|partnership|partners with",
    "Earnings & budgets": r"earnings|revenue|quarter|q[1-4]\b|profit|budget|spend(ing)?\b|forecast|outlook|billion|layoff|cuts?\b",
    "Customer experience": r"customer experience|loyalty|retention|churn|personali[sz]|satisfaction|\bcx\b|service",
}
THEMES_BY_INDUSTRY = {
    "advertising": {"Measurement & attribution": r"measure|attribution|viewab|incrementality|attention metric|\bmmm\b|audience measurement|nielsen",
                    "Retail & commerce media": r"retail media|commerce media|amazon ads|walmart connect|instacart",
                    "CTV & streaming": r"\bctv\b|connected tv|streaming|netflix|youtube|\bfast\b channels|hulu|roku",
                    "Social platforms": r"tiktok|meta\b|facebook|instagram|snap|pinterest|reddit|\bx\b|threads|linkedin",
                    "Search": r"search|google ads|\bseo\b|bing|perplexity",
                    "Agencies & holding groups": r"agency|agencies|wpp|omnicom|publicis|ipg|dentsu|havas|pitch",
                    "Creative & brand": r"creative|brand|campaign|ad of the|super bowl|influencer|creator"},
    "banking": {"Deposits & rates": r"deposit|interest rate|rates?\b|fed\b|yield|savings", "Lending & credit": r"loan|lending|credit|mortgage|card",
                "Payments": r"payment|pay\b|fintech|wallet|real-time|zelle|stablecoin", "Fraud & risk": r"fraud|scam|risk|cyber|breach"},
    "telecom": {"Pricing & bundles": r"price|pricing|bundle|plan|fee", "Broadband & fiber": r"broadband|fiber|5g|wireless|cable|bead",
                "Churn & subscribers": r"churn|subscriber|net adds|postpaid|prepaid"},
    "retail": {"E-commerce": r"e-?commerce|online|amazon|shopify|marketplace|delivery", "Stores": r"store|mall|footfall|closing|opens",
               "Pricing & tariffs": r"price|tariff|discount|promotion|inflation", "Loyalty & membership": r"loyalty|member|rewards"},
}
THEMES_BY_INDUSTRY["saas"] = {"Cloud & platforms": r"cloud|aws|azure|platform|saas", "Security": r"security|breach|cyber|ransomware"}
THEMES_BY_INDUSTRY["healthcare"] = {"Payers & insurance": r"payer|insur|medicare|medicaid|coverage", "Providers & hospitals": r"hospital|provider|clinic|health system"}
TIME_LIMIT = 20.0            # seconds for a whole "Fetch latest news"
REQUEST_TIMEOUT = 8.0        # seconds per request
OG_PER_SOURCE = 3            # article pages opened per source to find a missing picture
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
        cats = [(_c.text or _c.get("term") or "").strip() for _c in e.findall("category") + e.findall("atom:category", NS)]
        out.append({"source": src_name, "via": source, "title": _summary(title, 200), "url": link, "tags": tags_for(title, cats),
                    "published": _date(_text(e, "pubDate", "atom:published", "atom:updated")),
                    "summary": _summary(desc), "image": _image(e, link), "industry": industry})
    return out


def _norm_tag(t: str) -> str:
    t = re.sub(r"\s+", " ", html.unescape(t or "")).strip().lower()
    return "" if not t or t in GENERIC_TAGS or len(t) > 40 else t


def tags_for(title: str, categories: list[str] | None = None) -> list[str]:
    """The publisher's own categories, plus the meaningful words and two-word phrases of the headline."""
    tags = [_norm_tag(c) for c in categories or []]
    words = [w for w in re.findall(r"[a-z][a-z0-9&'-]+", (title or "").lower()) if w not in STOP and len(w) > 2]
    tags += [f"{a} {b}" for a, b in zip(words, words[1:])] + words
    seen, out = set(), []
    for t in tags:
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    return out[:20]


def themes_for(industry_id: str) -> dict[str, str]:
    return {**THEMES_BY_INDUSTRY.get(industry_id, {}), **THEMES_COMMON}


def item_themes(item: dict, industry_id: str) -> list[str]:
    text = " ".join([item.get("title", ""), item.get("summary", ""), " ".join(item.get("tags") or [])])
    return [name for name, rx in themes_for(industry_id).items() if re.search(rx, text, re.I)]


def topics_from(items_: list[dict], industry_id: str = "marketing") -> list[dict]:
    """Themes (by meaning) found in the fetched articles, most common first; at least two articles each."""
    from collections import Counter

    counts = Counter(t for i in items_ for t in item_themes(i, industry_id))
    return [{"topic": t, "count": n} for t, n in counts.most_common(MAX_TOPICS) if n >= 2]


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
    out = [i for i in load() if (not source or i["source"] == source)
           and (not industry or i.get("industry", "marketing") == industry)
           and (not topic or topic in item_themes(i, industry or i.get("industry", "marketing")))]
    return out[:limit]


def _source_for(name: str, url: str) -> Source:
    host = (urlsplit(url).hostname or "").lower()
    domain = host[4:] if host.startswith("www.") else host
    return Source(id=re.sub(r"[^a-z0-9]", "", name.lower())[:20] or "src", name=name, short=name,
                  domains=(domain,), min_delay=1.0)


def _fetch_source(src: Source, url: str, iid: str, fetcher_cls, deadline: float) -> tuple[list[dict], dict]:
    """One feed plus up to OG_PER_SOURCE picture lookups, stopping at the deadline. Runs in its own thread."""
    kw = {"timeout": REQUEST_TIMEOUT} if fetcher_cls is PoliteFetcher else {}
    fetcher = fetcher_cls([src], **kw)
    try:
        new = parse_feed(fetcher.get(url).body, src.short, src.owns, iid)
        slow = getattr(fetcher, "delay_for", None)
        looked = OG_PER_SOURCE if slow and new and slow(new[0]["url"], src) > 3 else 0   # site asks for long pauses: no extra pages
        for i in sorted(new, key=lambda i: i.get("published") or "", reverse=True):
            if looked >= OG_PER_SOURCE or time.monotonic() > deadline - REQUEST_TIMEOUT:
                break
            if i["image"] or i["via"] == "Google News":
                continue
            looked += 1
            try:
                i["image"] = og_image(fetcher.get(i["url"]).body, i["url"])
            except Exception:  # noqa: BLE001 - a missing picture is fine
                pass
        return new, {"items": len(new)}
    except Blocked as e:
        return [], {"skipped": str(e)}
    except Exception as e:  # noqa: BLE001 - one bad feed must not stop the others
        return [], {"error": f"{e.__class__.__name__}: {e}"}
    finally:
        fetcher.close()


def sync(industry: str = "marketing", fetcher_cls=PoliteFetcher, log=print, time_limit: float = TIME_LIMIT) -> dict:
    """Fetch every source for the industry in parallel, giving up on any still running after time_limit."""
    from concurrent.futures import ThreadPoolExecutor, wait

    iid, label, feeds = resolve(industry)
    have = {i["url"]: i for i in load()}
    stats: dict = {"industry": {"id": iid, "label": label}, "feeds": {}}
    deadline = time.monotonic() + time_limit
    pool = ThreadPoolExecutor(max_workers=max(1, len(feeds)))
    futs = {pool.submit(_fetch_source, _source_for(n, u), u, iid, fetcher_cls, deadline): n for n, u in feeds}
    done, pending = wait(futs, timeout=time_limit)
    pool.shutdown(wait=False, cancel_futures=True)   # a slow site keeps running in the background, unused
    for f in done:
        name = futs[f]
        new, st = f.result()
        st["new"] = sum(1 for i in new if i["url"] not in have) if "items" in st else None
        if st["new"] is None:
            st.pop("new")
        for i in new:
            old = have.get(i["url"])
            if old and old.get("image") and not i["image"]:
                i["image"] = old["image"]
            have[i["url"]] = i
        stats["feeds"][name] = st
    for f in pending:
        stats["feeds"][futs[f]] = {"skipped": f"no answer within {time_limit:.0f} s"}
    for name, st in stats["feeds"].items():
        log(f"{name}: {st}")
    stats["pictures"] = sum(1 for i in have.values() if i.get("industry") == iid and i.get("image"))
    stats["fetched_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    merged = sorted(have.values(), key=lambda i: i.get("published") or "", reverse=True)[:MAX_ITEMS]
    _path().write_text(json.dumps(merged), encoding="utf-8")
    _meta_path().write_text(json.dumps({**_meta(), iid: stats["fetched_at"]}), encoding="utf-8")
    return stats


def _meta_path():
    return config.KNOWLEDGE_DB.parent / "updates_meta.json"


def _meta() -> dict:
    try:
        return json.loads(_meta_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def last_fetched(industry: str) -> str | None:
    return _meta().get(resolve(industry)[0])
