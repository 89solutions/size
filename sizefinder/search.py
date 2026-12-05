"""Step 1: ask Google (via SerpAPI) which shops sell the product."""
from __future__ import annotations

import asyncio
import logging
from urllib.parse import parse_qs, urlparse

import httpx

from .models import Candidate, Query

log = logging.getLogger(__name__)
SERPAPI = "https://serpapi.com/search.json"

# Marketplaces / non-shops that only add noise for this use case.
SKIP_DOMAINS = (
    "google.", "youtube.", "pinterest.", "reddit.", "facebook.", "instagram.",
    "tiktok.", "wikipedia.", "twitter.", "x.com",
)


class SearchError(RuntimeError):
    pass


def domain(url: str) -> str:
    host = urlparse(url).netloc.lower()
    return host[4:] if host.startswith("www.") else host


def _unwrap_google(url: str) -> str:
    """Google sometimes hands back /url?q=<real url> redirect links."""
    p = urlparse(url)
    if "google." in p.netloc and p.path in ("/url", "/aclk"):
        q = parse_qs(p.query)
        for key in ("q", "url", "adurl"):
            if key in q:
                return q[key][0]
    return url


def build_search_text(q: Query) -> str:
    from .matching import normalize_department
    parts = [q.product]
    if q.department and normalize_department(q.product) != q.department:
        parts.insert(0, {"men": "mens", "women": "womens", "kids": "kids"}[q.department])
    if q.colour and q.colour.lower() not in q.product.lower():
        parts.append(q.colour)
    return " ".join(parts)


async def _serp(client: httpx.AsyncClient, key: str, **params) -> dict:
    r = await client.get(SERPAPI, params={**params, "api_key": key}, timeout=40)
    data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
    if r.status_code != 200 or "error" in data:
        msg = data.get("error") or f"HTTP {r.status_code}"
        # "no results" is not fatal
        if "hasn't returned any results" in str(msg):
            return {}
        raise SearchError(f"SerpAPI {params.get('engine')}: {msg}")
    return data


async def search(client: httpx.AsyncClient, q: Query, key: str, immersive_lookups: int = 3) -> list[Candidate]:
    """Google Shopping + normal Google results, de-duplicated by URL."""
    text = build_search_text(q)
    gl = q.country
    shopping, organic = await asyncio.gather(
        _serp(client, key, engine="google_shopping", q=text, gl=gl, hl="en"),
        _serp(client, key, engine="google", q=text + " buy", gl=gl, hl="en", num=30),
        return_exceptions=True,
    )
    if isinstance(shopping, Exception) and isinstance(organic, Exception):
        raise shopping

    out: list[Candidate] = []
    tokens: list[str] = []

    if isinstance(shopping, dict):
        for item in shopping.get("shopping_results", []) + shopping.get("inline_shopping_results", []):
            link = item.get("link") or item.get("product_link") or ""
            link = _unwrap_google(link)
            if link and "google." not in domain(link):
                out.append(Candidate(link, item.get("title", ""), item.get("source", ""),
                                     item.get("price"), "shopping"))
            tok = item.get("immersive_product_page_token")
            if tok:
                tokens.append(tok)
    else:
        log.warning("shopping search failed: %s", shopping)

    if isinstance(organic, dict):
        for item in organic.get("shopping_results", []) + organic.get("inline_shopping_results", []):
            link = _unwrap_google(item.get("link", ""))
            if link:
                out.append(Candidate(link, item.get("title", ""), item.get("source", ""),
                                     item.get("price"), "shopping"))
        for item in organic.get("organic_results", []):
            link = item.get("link", "")
            if link:
                out.append(Candidate(link, item.get("title", ""), item.get("source", "") or domain(link),
                                     None, "organic"))
    else:
        log.warning("organic search failed: %s", organic)

    # Google Shopping often only links to its own product page; the "immersive"
    # product API lists every store selling that product with direct links.
    if tokens and immersive_lookups > 0:
        results = await asyncio.gather(
            *(_serp(client, key, engine="google_immersive_product", page_token=t, gl=gl, hl="en")
              for t in tokens[:immersive_lookups]),
            return_exceptions=True,
        )
        for res in results:
            if isinstance(res, Exception):
                log.warning("immersive lookup failed: %s", res)
                continue
            pr = res.get("product_results", {})
            for store in pr.get("stores", []):
                link = _unwrap_google(store.get("link", ""))
                if link:
                    out.append(Candidate(link, store.get("title") or pr.get("title", ""),
                                         store.get("name", ""), store.get("price"), "immersive"))

    seen: set[str] = set()
    deduped = []
    for c in out:
        d = domain(c.url)
        if not d or any(s in d for s in SKIP_DOMAINS):
            continue
        key_ = c.url.split("#")[0].rstrip("/")
        if key_ in seen:
            continue
        seen.add(key_)
        deduped.append(c)
    return deduped
