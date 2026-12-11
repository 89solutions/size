"""Step 2: visit each shop and decide whether the exact size/colour is in stock."""
from __future__ import annotations

import asyncio
import logging

import httpx

from . import fetch
from .blocklist import Blocklist
from .browser_check import BrowserChecker, BrowserOutcome
from .extractors import ProductInfo, shopify, structured
from .matching import DEPT_LABEL, colour_matches, department_matches, product_score, size_matches
from .models import Candidate, Query, Result, Stock
from .search import build_search_text, domain

log = logging.getLogger(__name__)

MIN_PRODUCT_SCORE = 0.6   # share of query words that must appear in the shop's product title/URL
MAX_PAGES_PER_SHOP = 3
MAX_SHOPIFY_PRODUCTS = 6


class Context:
    def __init__(self, client: httpx.AsyncClient, browser: BrowserChecker | None, ai=None,
                 blocklist: Blocklist | None = None):
        self.client = client
        self.browser = browser
        self.ai = ai
        self.blocklist = blocklist or Blocklist(path=None)


def evaluate(info: ProductInfo, q: Query, shop: str) -> Result:
    """Turn what an extractor found into a verdict for the wanted size/colour."""
    base = Result(url=info.url, shop=shop, status=Stock.UNKNOWN, title=info.title,
                  price=info.price, method=info.method)

    if q.department:
        title_text = " ".join(filter(None, [info.title, info.url]))
        if department_matches(q.department, title_text, info.extra_text) is False:
            base.status = Stock.NOT_FOUND
            base.detail = f"not a {DEPT_LABEL[q.department]} listing"
            return base

    pool = info.variants
    if q.department:  # e.g. drop "UK 12 Junior" variants from an adult search
        pool = [v for v in pool if department_matches(q.department, f"{v.label} {v.size or ''}") is not False]
    colour_vals = [v for v in pool if v.colour]
    if q.colour and colour_vals:
        pool = [v for v in pool if colour_matches(q.colour, v.colour)]
        if not pool:
            got = sorted({v.colour for v in colour_vals})
            base.status, base.detail = Stock.NOT_FOUND, f"not sold in {q.colour} here (colours: {', '.join(got)[:120]})"
            base.colour_confirmed = False
            return base
        base.colour_confirmed = True
    else:
        base.colour_confirmed = colour_matches(q.colour, info.title, info.extra_text, info.url)
        if base.colour_confirmed is False:
            base.status, base.detail = Stock.NOT_FOUND, f"listing doesn't mention {q.colour} (different colourway?)"
            return base

    base.sizes_in_stock = list(dict.fromkeys(
        (v.size or v.label) for v in pool if v.available and (v.size or v.label)))

    matching = [v for v in pool if size_matches(q.size, v.size) or (not v.size and size_matches(q.size, v.label))]
    if matching:
        avail = [v.available for v in matching]
        hit = next((v for v in matching if v.available), None)
        if hit:
            base.status, base.price = Stock.IN_STOCK, hit.price or base.price
            base.detail = f"size {hit.size or hit.label} available"
        elif all(a is False for a in avail):
            base.status, base.detail = Stock.OUT_OF_STOCK, f"size {matching[0].size or matching[0].label} sold out"
        else:
            base.detail = "size listed but stock not shown"
    elif pool:
        base.status = Stock.SIZE_NOT_LISTED
        base.detail = "size not offered"
    else:
        base.detail = info.note or "no per-size data on page"
        if info.available is False:
            base.status, base.detail = Stock.OUT_OF_STOCK, "whole product sold out"
    return base


def _from_ai(data: dict, url: str, shop: str, q: Query) -> Result:
    status = {
        "in_stock": Stock.IN_STOCK, "out_of_stock": Stock.OUT_OF_STOCK,
        "not_offered": Stock.SIZE_NOT_LISTED, "unknown": Stock.UNKNOWN,
    }[data.get("size_status", "unknown")]
    colour = {"yes": True, "no": False}.get(data.get("colour_matches"))
    if not data.get("is_product_page") or not data.get("matches_product") or data.get("department_matches") == "no":
        status = Stock.NOT_FOUND
    elif q.colour and colour is False:
        status = Stock.NOT_FOUND
    return Result(url=url, shop=shop, status=status, title=data.get("product_title", ""),
                  price=data.get("price") or None, method="ai", detail=data.get("evidence", ""),
                  colour_confirmed=colour, sizes_in_stock=data.get("sizes_in_stock") or [])


async def _get_page(ctx: Context, url: str) -> fetch.Page | None:
    try:
        page = await fetch.get(ctx.client, url)
    except httpx.HTTPError as e:
        log.debug("fetch %s failed: %s", url, e)
        page = None
    return page


def _from_browser(o: BrowserOutcome, cand: Candidate, shop: str, q: Query) -> Result | None:
    """Turn a browser check into a result, or None if it couldn't decide."""
    if o.status is None:
        return None
    texts = (o.title, o.url, cand.title)
    if product_score(q.product, *texts) < MIN_PRODUCT_SCORE:
        return Result(o.url, shop, Stock.NOT_FOUND, o.title, cand.price, method="browser",
                      detail="page doesn't look like this product")
    if q.department and department_matches(q.department, " ".join(t for t in texts if t)) is False:
        return Result(o.url, shop, Stock.NOT_FOUND, o.title, cand.price, method="browser",
                      detail=f"not a {DEPT_LABEL[q.department]} listing")
    colour = colour_matches(q.colour, *texts) if q.colour else True
    detail = o.detail if colour else f"{o.detail} (colour not confirmed: check it's {q.colour})"
    title = (cand.title or o.title.split(" | ")[0]).strip()
    return Result(o.url, shop, o.status, title, cand.price, method="browser", detail=detail,
                  colour_confirmed=True if colour else None, sizes_in_stock=o.sizes_in_stock)


async def _check_shopify(ctx: Context, base: str, urls: list[str], q: Query, shop: str) -> list[Result]:
    handles: list[str] = []
    for u in urls:
        h = shopify.handle_from_url(u)
        if h and h not in handles:
            handles.append(h)
    # The store's own search finds other colourways / listings Google didn't show.
    for h, title in await shopify.search_handles(ctx.client, base, build_search_text(q)):
        # Suggest results carry no brand/vendor, so be lenient here; the full check
        # below (with vendor) applies MIN_PRODUCT_SCORE.
        if h not in handles and product_score(q.product, title, h.replace("-", " ")) >= 0.4:
            handles.append(h)
    infos = await asyncio.gather(*(shopify.product(ctx.client, base, h) for h in handles[:MAX_SHOPIFY_PRODUCTS]))
    results = []
    for info in infos:
        if info is None:
            continue
        if product_score(q.product, info.title, info.url, info.extra_text) < MIN_PRODUCT_SCORE:
            continue
        results.append(evaluate(info, q, shop))
    return results


def _check_yourself(cands: list[Candidate], shop: str, q: Query, why: str) -> list[Result]:
    """One "open this link and look" entry per product page Google gave us for the shop."""
    want = f"size {q.size}" + (f" in {q.colour}" if q.colour else "")
    return [Result(c.url, shop, Stock.CHECK_YOURSELF, c.title, c.price, method="",
                   detail=f"{why} - open the page to check {want}")
            for c in cands[:MAX_PAGES_PER_SHOP]]


async def check_shop(ctx: Context, cands: list[Candidate], q: Query) -> list[Result]:
    shop = cands[0].source or domain(cands[0].url)
    dom = domain(cands[0].url)
    urls = [c.url for c in cands]

    since = ctx.blocklist.blocked_since(dom)
    if since:
        return _check_yourself(cands, shop, q, f"shop doesn't allow automated checks (seen {since:%d %b})")

    first = await _get_page(ctx, urls[0])
    if first is not None and fetch.looks_blocked(first):
        # Don't keep knocking: skip the rest of this shop now and for the next few days.
        ctx.blocklist.add(dom)
        return _check_yourself(cands, shop, q, "shop doesn't allow automated checks")
    if first is not None and first.ok:
        ctx.blocklist.remove(dom)

    if first is not None and first.ok and (shopify.is_shopify(first.text) or shopify.handle_from_url(first.url)):
        res = await _check_shopify(ctx, shopify.origin(first.url), [first.url] + urls[1:], q, shop)
        if res:
            return res

    results: list[Result] = []
    pages = [first] + [await _get_page(ctx, u) for u in urls[1:MAX_PAGES_PER_SHOP]]
    for cand, page in zip(cands, pages):
        if page is None:
            results.append(Result(cand.url, shop, Stock.ERROR, cand.title, cand.price, detail="could not load page"))
            continue
        if fetch.looks_blocked(page):
            results.extend(_check_yourself([cand], shop, q, "shop doesn't allow automated checks"))
            continue
        if not page.ok:
            results.append(Result(cand.url, shop, Stock.ERROR, cand.title, cand.price,
                                  detail=f"page didn't load (HTTP {page.status})"))
            continue
        info = structured.from_woocommerce(page.text, page.url) or structured.from_jsonld(page.text, page.url)
        r: Result | None = None
        if info and info.variants:
            if product_score(q.product, info.title, info.extra_text, page.url) < MIN_PRODUCT_SCORE:
                results.append(Result(page.url, shop, Stock.NOT_FOUND, info.title, detail="different product"))
                continue
            r = evaluate(info, q, shop)
            r.price = r.price or cand.price
            if r.status is not Stock.UNKNOWN:
                results.append(r)
                continue

        # No usable stock data in the page source: look at it in a real browser,
        # where the size picker has been drawn by the shop's scripts.
        html = page.text
        note = ""
        if ctx.browser:
            outcome = await ctx.browser.check(page.url, q)
            if outcome is not None:
                if outcome.blocked:
                    results.extend(_check_yourself([cand], shop, q, outcome.detail))
                    continue
                html = outcome.html or html
                note = outcome.detail
                br = _from_browser(outcome, cand, shop, q)
                if br is not None:
                    results.append(br)
                    continue

        if ctx.ai:
            data = await ctx.ai.read(html, page.url, q)
            if data:
                r = _from_ai(data, page.url, shop, q)
                r.price = r.price or cand.price
                results.append(r)
                continue
        if r is None:
            r = evaluate(info, q, shop) if info else Result(page.url, shop, Stock.UNKNOWN, cand.title, cand.price)
        if r.status is Stock.UNKNOWN:
            hints = [note] if note else []
            if not ctx.browser:
                hints.append("install browser support to check the size picker")
            if not ctx.ai:
                hints.append("or set ANTHROPIC_API_KEY to read the page with AI")
            r.detail = "; ".join(filter(None, [r.detail or "no stock data in the page", *hints]))
        results.append(r)
    return results
