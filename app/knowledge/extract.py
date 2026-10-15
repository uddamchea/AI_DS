"""Turn fetched HTML / PDF into clean text passages with titles and page numbers."""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from urllib.parse import urldefrag, urljoin

from bs4 import BeautifulSoup

MIN_CHARS = 400          # thinner pages are navigation shells or login walls, not knowledge
MAX_PDF_PAGES = 250
CHUNK_CHARS = 1100
CHUNK_OVERLAP = 150
_TITLE_SUFFIX = re.compile(r"\s*[|\-–—]\s*(IAB|Interactive Advertising Bureau|ANA|Association of National Advertisers)\b.*$", re.I)
_GATED = re.compile(r"members?[- ]only|log ?in to (view|access|download)|sign in to (view|access)|become a member", re.I)


@dataclass
class Extracted:
    title: str
    kind: str                                   # "html" | "pdf"
    pages: list[tuple[int | None, str]]         # (page number or None, text)
    links: list[str] = field(default_factory=list)  # absolute PDF links found in HTML

    @property
    def chars(self) -> int:
        return sum(len(t) for _, t in self.pages)


def _tidy(text: str) -> str:
    lines, prev = [], None
    for raw in text.replace("\xa0", " ").splitlines():
        line = re.sub(r"[ \t]+", " ", raw).strip()
        if line and line != prev:
            lines.append(line)
        prev = line or prev
    return "\n".join(lines)


def _clean_title(t: str) -> str:
    return _TITLE_SUFFIX.sub("", re.sub(r"\s+", " ", t or "").strip()).strip()


def extract_html(url: str, body: bytes) -> Extracted | None:
    soup = BeautifulSoup(body, "html.parser")
    og = soup.find("meta", attrs={"property": "og:title"})
    title = _clean_title((og.get("content") if og else "") or (soup.title.string if soup.title and soup.title.string else "")
                         or (soup.h1.get_text(" ") if soup.h1 else ""))
    links = []
    for a in soup.find_all("a", href=True):
        href = urldefrag(urljoin(url, a["href"]))[0]
        if href.lower().split("?")[0].endswith(".pdf") and href not in links:
            links.append(href)
    for t in soup(["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "iframe", "button"]):
        t.decompose()
    root = soup.find("main") or soup.find("article") or soup.body or soup
    text = _tidy(root.get_text("\n"))
    if len(text) < MIN_CHARS or (_GATED.search(text) and len(text) < 1500):
        return None
    return Extracted(title or url, "html", [(None, text)], links)


def extract_pdf(url: str, body: bytes) -> Extracted | None:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(body))
        if reader.is_encrypted and not reader.decrypt(""):
            return None
        pages = []
        for i, page in enumerate(reader.pages[:MAX_PDF_PAGES], start=1):
            text = _tidy(page.extract_text() or "")
            if text:
                pages.append((i, text))
        meta = (reader.metadata.title if reader.metadata else "") or ""
    except Exception:  # noqa: BLE001 - corrupt or exotic PDFs are skipped, never fatal
        return None
    ex = Extracted("", "pdf", pages)
    if ex.chars < MIN_CHARS:
        return None
    first = next((ln for ln in pages[0][1].splitlines() if len(ln) >= 8), "")
    title = meta if meta and not re.match(r"(microsoft word|untitled|\w+\.(docx?|indd))", meta, re.I) else first
    ex.title = _clean_title(title) or url.rsplit("/", 1)[-1]
    return ex


def extract(url: str, content_type: str, body: bytes) -> Extracted | None:
    path = url.lower().split("?")[0]
    if content_type == "application/pdf" or path.endswith(".pdf"):
        return extract_pdf(url, body)
    if content_type in ("text/html", "application/xhtml+xml", "") or path.endswith((".html", ".htm")):
        return extract_html(url, body)
    return None


def chunk(text: str, size: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split on line boundaries into ~size-character passages with a little overlap."""
    pieces: list[str] = []
    for line in text.splitlines():
        while len(line) > size:  # one enormous line: cut at a sentence/space near the limit
            cut = max(line.rfind(". ", 0, size), line.rfind(" ", 0, size))
            cut = cut + 1 if cut > size // 2 else size
            pieces.append(line[:cut].strip())
            line = line[cut:].strip()
        if line:
            pieces.append(line)
    chunks, cur = [], ""
    for p in pieces:
        if cur and len(cur) + len(p) + 1 > size:
            chunks.append(cur)
            tail = cur[-overlap:]
            cur = tail[tail.find(" ") + 1:] if overlap and " " in tail else ""
        cur = (cur + "\n" + p) if cur else p
    if cur.strip():
        chunks.append(cur)
    return chunks
