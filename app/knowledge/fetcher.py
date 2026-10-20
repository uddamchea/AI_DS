"""Polite, allowlist-enforcing HTTP fetcher.

Guarantees, enforced in code rather than by convention:
  * only hosts owned by a configured Source are ever requested (including every redirect hop);
  * robots.txt is honoured, including Crawl-delay;
  * requests to one host are rate limited; responses are size capped; identifying User-Agent.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from urllib import robotparser
from urllib.parse import urljoin, urlsplit

import httpx

from .sources import Source, source_for_url

USER_AGENT = "AIDataScientist-MarketingAgent/1.0 (local research tool; respects robots.txt)"
MAX_BYTES = 25 * 1024 * 1024
MAX_REDIRECTS = 5


class Blocked(Exception):
    """The request was refused by policy (host not allowed, robots.txt, size...)."""


@dataclass
class Fetched:
    url: str            # final URL after redirects
    status: int
    content_type: str
    body: bytes


class PoliteFetcher:
    def __init__(self, sources, schemes=("https",), sleep=time.sleep, clock=time.monotonic,
                 client: httpx.Client | None = None, max_delay: float = 20.0, timeout: float = 30.0):
        self.sources = tuple(sources)
        self.schemes = schemes
        self._sleep, self._clock = sleep, clock
        self._client = client or httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,application/xml,text/xml,*/*;q=0.5"},
            timeout=httpx.Timeout(timeout, connect=min(10.0, timeout)),
            follow_redirects=False,
        )
        self._robots: dict[str, robotparser.RobotFileParser | None] = {}
        self._last: dict[str, float] = {}
        self._max_delay = max_delay

    def close(self) -> None:
        self._client.close()

    # ---- policy ------------------------------------------------------------------
    def source_for(self, url: str) -> Source | None:
        return next((s for s in self.sources if s.owns(url)), None)

    def check_allowed(self, url: str) -> Source:
        parts = urlsplit(url)
        if parts.scheme not in self.schemes:
            raise Blocked(f"scheme not allowed: {parts.scheme}")
        src = self.source_for(url)
        if src is None:
            raise Blocked(f"host not on the authoritative-source allowlist: {parts.hostname}")
        return src

    def _robots_for(self, url: str, src: Source) -> robotparser.RobotFileParser:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            rp = robotparser.RobotFileParser()
            try:
                r = self._client.get(origin + "/robots.txt")
                if r.status_code == 200:
                    rp.parse(r.text.splitlines())
                elif r.status_code < 400 or 400 <= r.status_code < 500 and r.status_code not in (401, 403, 429):
                    rp.allow_all = True      # no robots.txt (404 etc.): nothing is disallowed (RFC 9309)
                else:
                    rp.disallow_all = True   # 401/403/429/5xx: unreachable or forbidden -> assume not allowed
                self._last[parts.netloc] = self._clock()
            except httpx.HTTPError:
                rp.disallow_all = True       # cannot read the rules: do not crawl (fail closed)
            self._robots[origin] = rp
        return self._robots[origin]

    def delay_for(self, url: str, src: Source) -> float:
        rp = self._robots_for(url, src)
        crawl = (rp.crawl_delay(USER_AGENT) or rp.crawl_delay("*")) if rp else None
        return min(max(src.min_delay, float(crawl or 0)), self._max_delay)

    def _wait(self, netloc: str, delay: float) -> None:
        last = self._last.get(netloc)
        if last is not None:
            gap = delay - (self._clock() - last)
            if gap > 0:
                self._sleep(gap)
        self._last[netloc] = self._clock()

    # ---- fetching ----------------------------------------------------------------
    def get(self, url: str) -> Fetched:
        for _ in range(MAX_REDIRECTS + 1):
            src = self.check_allowed(url)            # re-checked on every hop
            rp = self._robots_for(url, src)
            if rp is not None and not rp.can_fetch(USER_AGENT, url):
                raise Blocked(f"disallowed by robots.txt: {url}")
            self._wait(urlsplit(url).netloc, self.delay_for(url, src))
            try:
                with self._client.stream("GET", url) as r:
                    if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                        url = urljoin(url, r.headers["location"])
                        continue
                    body = bytearray()
                    for chunk in r.iter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            raise Blocked(f"response larger than {MAX_BYTES // 2**20} MB: {url}")
                    return Fetched(str(r.url), r.status_code, r.headers.get("content-type", "").split(";")[0].strip().lower(), bytes(body))
            except httpx.HTTPError as e:
                raise Blocked(f"network error for {url}: {e}") from e
        raise Blocked(f"too many redirects: {url}")
