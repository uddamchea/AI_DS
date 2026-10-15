"""Command line for the knowledge library.

    uv run python -m app.knowledge sync            # quick: seed pages of each source
    uv run python -m app.knowledge sync --full     # also walk sitemaps/feeds (slow: ANA asks for 15 s between requests)
    uv run python -m app.knowledge status
    uv run python -m app.knowledge search "viewable impression definition"
"""
from __future__ import annotations

import argparse
import sys

from .. import config
from . import get_index, library_status, passage_dict, search, start_sync, sync_manager
from .sources import load_sources


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.knowledge")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("sync", help="fetch and index the authoritative sources")
    sp.add_argument("--full", action="store_true", help="also discover pages from sitemaps/feeds")
    sp.add_argument("--force", action="store_true", help="re-fetch pages even if recently indexed")
    sp.add_argument("--source", action="append", help="limit to a source id (iab, ana); repeatable")
    sp.add_argument("--max-pages", type=int, default=None)
    sub.add_parser("status", help="show what is indexed")
    sq = sub.add_parser("search", help="search the local library")
    sq.add_argument("query", nargs="+")
    sub.add_parser("clear", help="delete the local library")
    a = ap.parse_args(argv)

    if a.cmd == "sync":
        wanted = set(a.source or [s.id for s in load_sources()])
        import time
        from . import sync as sync_mod
        from .fetcher import PoliteFetcher
        index, srcs = get_index(), [s for s in load_sources() if s.id in wanted]
        fetcher = PoliteFetcher(srcs)
        try:
            for s in srcs:
                print(f"== {s.name} ({', '.join(s.domains)}); delay {s.min_delay:g}s+")
                st = sync_mod.sync_source(s, index, fetcher, quick=not a.full,
                                          max_pages=a.max_pages or (config.KNOWLEDGE_MAX_PAGES if a.full else 25),
                                          ttl_days=config.KNOWLEDGE_TTL_DAYS, force=a.force, log=lambda m: print("  " + m))
                print("  result:", st)
        except KeyboardInterrupt:
            print("stopped")
        finally:
            fetcher.close()
        return 0
    if a.cmd == "status":
        st = library_status()
        for s in st["sources"]:
            print(f"{s['short']:4s} {s['docs']:4d} docs {s['passages']:6d} passages  last: {s['last_fetched'] or 'never'}  [{', '.join(s['domains'])}]")
        print(f"skipped (thin/gated): {st['skipped']}   index: {config.KNOWLEDGE_DB}")
        return 0
    if a.cmd == "search":
        q = " ".join(a.query)
        hits = search(q, k=6)
        for p in hits:
            d = passage_dict(p, q)
            print(f"[{d['org']}] {d['title']}" + (f" (p.{d['page']})" if d["page"] else "") + f"\n  {d['url']}\n  {d['snippet']}\n")
        if not hits:
            print("no matches (run: uv run python -m app.knowledge sync)")
        return 0
    if a.cmd == "clear":
        get_index().clear()
        print("cleared")
    return 0


if __name__ == "__main__":
    sys.exit(main())
