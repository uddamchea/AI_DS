"""The authoritative sources the marketing agent may consult.

Only these domains are ever fetched (see fetcher.py). Edit the defaults here, or point
DS_SOURCES_FILE at a JSON file shaped like a list of these dicts, to change them.

NOTE: the Association of National Advertisers is ana.net. ana.com is an unrelated IT company.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from .. import config


@dataclass(frozen=True)
class Source:
    id: str                       # short key used in the index and in citations
    name: str                     # full organisation name
    short: str                    # label shown in the UI ("IAB")
    domains: tuple[str, ...]      # the only hosts (and their subdomains) that may be fetched
    seeds: tuple[str, ...] = ()   # always-indexed starting pages (fast "quick sync")
    discovery: tuple[str, ...] = ()   # sitemap / RSS URLs used to find more pages
    priority: str = r"guideline|glossary|measurement|standard|definition|framework|taxonomy|metric|best-practice|playbook|mkc"
    min_delay: float = 1.0        # seconds between requests (raised to the site's Crawl-delay)
    note: str = ""

    def owns(self, url: str) -> bool:
        host = (urlsplit(url).hostname or "").lower()
        return any(host == d or host.endswith("." + d) for d in self.domains)

    def is_priority(self, url: str) -> bool:
        return bool(re.search(self.priority, url, re.I))


IAB = Source(
    id="iab",
    name="Interactive Advertising Bureau (IAB)",
    short="IAB",
    domains=("iab.com",),
    seeds=(
        "https://www.iab.com/guidelines/",
        "https://www.iab.com/wp-content/uploads/2016/04/Glossary-Formatted.pdf",
        "https://www.iab.com/wp-content/uploads/2019/07/IAB_Digital-Video-Glossary-2018.pdf",
        "https://www.iab.com/wp-content/uploads/2015/06/MRC-Viewable-Ad-Impression-Measurement-Guideline.pdf",
        "https://www.iab.com/wp-content/uploads/2025/11/IAB_MRC_Attention_Measurement_Guidelines_November_2025.pdf",
        "https://www.iab.com/wp-content/uploads/2024/01/IAB_Retail_Media_Measurement_Guidelines_January2024.pdf",
    ),
    discovery=("https://www.iab.com/sitemap_index.xml",),
)

ANA = Source(
    id="ana",
    name="Association of National Advertisers (ANA)",
    short="ANA",
    domains=("ana.net",),
    seeds=(
        "https://www.ana.net/content/show/id/accountability-ethics-code",
        "https://www.ana.net/measurement",
        "https://www.ana.net/media",
        "https://www.ana.net/data",
        "https://www.ana.net/brand",
        "https://www.ana.net/technology",
    ),
    discovery=("https://www.ana.net/static/ana_all_mkc_content.rss",),
    min_delay=15.0,  # the site's robots.txt asks for a 15 s crawl delay
    note="Much Marketing Knowledge Center content is members-only; only public pages are indexed.",
)

OPENSTAX = Source(
    id="openstax",
    name="OpenStax, Principles of Marketing (Rice University, CC BY 4.0)",
    short="OpenStax",
    domains=("openstax.org",),
    seeds=("https://assets.openstax.org/oscms-prodcms/media/documents/principles-marketing_-_WEB.pdf",),
    note="Free textbook (Gomez-Arias et al., 2023), licensed CC BY 4.0: reuse allowed with attribution.",
)

DEFAULT_SOURCES: tuple[Source, ...] = (IAB, ANA, OPENSTAX)


def load_sources() -> tuple[Source, ...]:
    if not config.SOURCES_FILE:
        return DEFAULT_SOURCES
    raw = json.loads(Path(config.SOURCES_FILE).read_text(encoding="utf-8"))
    out = []
    for d in raw:
        d = dict(d)
        for k in ("domains", "seeds", "discovery"):
            d[k] = tuple(d.get(k, ()))
        d.setdefault("short", d["id"].upper())
        out.append(Source(**d))
    return tuple(out)


def by_id(source_id: str) -> Source | None:
    return next((s for s in load_sources() if s.id == source_id), None)


def source_for_url(url: str) -> Source | None:
    return next((s for s in load_sources() if s.owns(url)), None)
