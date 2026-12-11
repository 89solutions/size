"""Search -> group by shop -> check every shop concurrently, streaming results as they land."""
from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from typing import AsyncIterator

from . import fetch
from .blocklist import DEFAULT_PATH, Blocklist
from .browser_check import BrowserChecker, browser_available
from .checker import Context, check_shop
from .config import Settings
from .models import Candidate, Query, Result, Stock
from .search import domain, search

log = logging.getLogger(__name__)

RANK = {Stock.IN_STOCK: 0, Stock.CHECK_YOURSELF: 1, Stock.UNKNOWN: 2, Stock.OUT_OF_STOCK: 3,
        Stock.SIZE_NOT_LISTED: 4, Stock.NOT_FOUND: 5, Stock.ERROR: 6}


def group_by_shop(cands: list[Candidate]) -> list[list[Candidate]]:
    groups: "OrderedDict[str, list[Candidate]]" = OrderedDict()
    for c in cands:
        groups.setdefault(domain(c.url), []).append(c)
    return list(groups.values())


async def run(q: Query, settings: Settings, urls: list[str] | None = None) -> AsyncIterator[dict]:
    """Yield progress events: status, candidates, result (one per product checked), done."""
    browser = None
    if settings.use_browser != "off":
        if browser_available():
            browser = BrowserChecker(concurrency=3)
        elif settings.use_browser == "on":
            yield {"type": "status", "message": "Browser checks are on but Playwright isn't installed (see README)."}
    blocklist = Blocklist(settings.blocklist_path or DEFAULT_PATH, ignore=settings.recheck_blocked)
    ai = None
    if settings.anthropic_enabled:
        try:
            from .extractors.ai import AIReader
            ai = AIReader(settings.llm_model)
        except ImportError:
            yield {"type": "status", "message": "anthropic package not installed - AI page reading disabled"}

    async with fetch.make_client(settings.timeout) as client:
        try:
            if urls:
                cands = [Candidate(u, origin="manual") for u in urls]
            else:
                if not settings.serpapi_key:
                    from .config import env_file_candidates
                    looked = ", ".join(str(p) for p in env_file_candidates() if p.name == ".env")
                    yield {"type": "error", "message": (
                        "SERPAPI_KEY is not set. Put a line like SERPAPI_KEY=your_key in a file named .env "
                        f"(looked in: {looked}), or pass URLs to check directly.")}
                    return
                yield {"type": "status", "message": "Searching Google…"}
                cands = await search(client, q, settings.serpapi_key, settings.immersive_lookups)

            groups = group_by_shop(cands)
            yield {"type": "candidates", "shops": [domain(g[0].url) for g in groups], "count": len(cands)}

            ctx = Context(client, browser, ai, blocklist)
            sem = asyncio.Semaphore(settings.concurrency)

            async def one(group: list[Candidate]) -> list[Result]:
                async with sem:
                    try:
                        return await asyncio.wait_for(check_shop(ctx, group, q), timeout=90)
                    except Exception as e:  # one bad shop must not sink the run
                        log.debug("shop %s failed", group[0].url, exc_info=True)
                        return [Result(group[0].url, group[0].source or domain(group[0].url), Stock.ERROR,
                                       group[0].title, group[0].price, detail=f"{type(e).__name__}: {e}"[:200])]

            for fut in asyncio.as_completed([one(g) for g in groups]):
                for r in sorted(await fut, key=lambda r: RANK[r.status]):
                    yield {"type": "result", **r.to_dict()}
            if browser and browser.unavailable_reason:
                yield {"type": "status", "message": f"Browser checks skipped: {browser.unavailable_reason}."}
            yield {"type": "done"}
        finally:
            blocklist.save()
            if browser:
                await browser.close()
