"""End-to-end run against fake SerpAPI + fake shops (no network)."""
import json

import httpx
import pytest

from sizefinder import fetch, pipeline
from sizefinder.config import Settings
from sizefinder.models import Query

SHOPPING = {"shopping_results": [
    {"title": "Dr. Martens 1460 Vegan Boots", "link": "https://shopify-store.example/products/1460-vegan-brown",
     "source": "Boot Shop", "price": "£159.00", "immersive_product_page_token": "tok1"},
    {"title": "Dr Martens 1460 Vegan", "product_link": "https://www.google.com/shopping/product/1",
     "source": "Google only"},
]}
ORGANIC = {"organic_results": [
    {"title": "1460 Vegan Boots", "link": "https://bigretail.example/1460-vegan-brown.html"},
    {"title": "Blocked", "link": "https://blocked.example/p/1460"},
    {"title": "Reddit thread", "link": "https://www.reddit.com/r/boots/x"},
]}
IMMERSIVE = {"product_results": {"title": "Dr. Martens 1460 Vegan", "stores": [
    {"name": "Second Shopify", "link": "https://second.example/collections/boots", "price": "£155.00"},
]}}

def product_js(handle, colour, avail12):
    return {"title": f"1460 Vegan Boot {colour}", "vendor": "Dr. Martens", "handle": handle, "tags": [], "price": 15900,
            "options": [{"name": "Size", "values": ["11", "12"]}],
            "variants": [{"title": "11", "options": ["11"], "available": True, "price": 15900},
                         {"title": "12", "options": ["12"], "available": avail12, "price": 15900}]}

LD = {"@type": "ProductGroup", "name": "Dr. Martens 1460 Vegan Brown", "hasVariant": [
    {"@type": "Product", "size": "UK 12", "color": "Brown",
     "offers": {"@type": "Offer", "price": "149", "priceCurrency": "GBP", "availability": "InStock"}}]}


HITS: list[str] = []


def handler(req: httpx.Request) -> httpx.Response:
    u = req.url
    HITS.append(u.host)
    if u.host == "serpapi.com":
        eng = u.params["engine"]
        body = {"google_shopping": SHOPPING, "google": ORGANIC, "google_immersive_product": IMMERSIVE}[eng]
        return httpx.Response(200, json=body)
    if u.host == "shopify-store.example":
        if u.path == "/products/1460-vegan-brown":
            return httpx.Response(200, text='<script src="https://cdn.shopify.com/x.js"></script>')
        if u.path == "/products/1460-vegan-brown.js":
            return httpx.Response(200, json=product_js("1460-vegan-brown", "Brown", True))
        if u.path == "/search/suggest.json":
            return httpx.Response(200, json={"resources": {"results": {"products": [
                {"handle": "1460-vegan-black", "title": "1460 Vegan Boot Black"}]}}})
        if u.path == "/products/1460-vegan-black.js":
            return httpx.Response(200, json=product_js("1460-vegan-black", "Black", True))
    if u.host == "second.example":
        if u.path == "/collections/boots":
            return httpx.Response(200, text="<html>Shopify.shop = 'x'</html>")
        if u.path == "/search/suggest.json":
            return httpx.Response(200, json={"resources": {"results": {"products": [
                {"handle": "dm-1460-vegan-brown", "title": "Dr Martens 1460 Vegan Boot Brown"}]}}})
        if u.path == "/products/dm-1460-vegan-brown.js":
            return httpx.Response(200, json=product_js("dm-1460-vegan-brown", "Brown", False))
    if u.host == "bigretail.example":
        return httpx.Response(200, text=f'<script type="application/ld+json">{json.dumps(LD)}</script>')
    if u.host == "blocked.example":
        return httpx.Response(403, text="<title>Just a moment...</title>")
    return httpx.Response(404)


@pytest.fixture
def settings(monkeypatch, tmp_path):
    HITS.clear()
    monkeypatch.setattr(fetch, "make_client",
                        lambda timeout=20: httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True))
    return Settings(serpapi_key="test", anthropic_enabled=False, llm_model="x", country="uk",
                    concurrency=4, use_browser=False, blocklist_path=tmp_path / "blocked.json")


async def test_end_to_end(settings):
    events = [e async for e in pipeline.run(Query("Dr Martens 1460 vegan boots", "12", "brown"), settings)]
    assert events[-1]["type"] == "done"
    shops = next(e for e in events if e["type"] == "candidates")["shops"]
    assert "reddit.com" not in shops and not any("google" in s for s in shops)
    res = {(e["url"]): e for e in events if e["type"] == "result"}

    assert res["https://shopify-store.example/products/1460-vegan-brown"]["status"] == "in_stock"
    assert res["https://shopify-store.example/products/1460-vegan-black"]["status"] == "not_found"  # wrong colour
    assert res["https://second.example/products/dm-1460-vegan-brown"]["status"] == "out_of_stock"
    assert res["https://bigretail.example/1460-vegan-brown.html"]["status"] == "in_stock"
    blocked = res["https://blocked.example/p/1460"]
    assert blocked["status"] == "check_yourself" and "size 12 in brown" in blocked["detail"]
    # ordering inside the stream: check-yourself results are reported, not dropped
    assert sum(e["type"] == "result" and e["status"] == "check_yourself" for e in events) == 1


async def test_blocked_shop_is_remembered(settings):
    q = Query("Dr Martens 1460 vegan boots", "12", "brown")
    _ = [e async for e in pipeline.run(q, settings)]
    assert HITS.count("blocked.example") == 1
    assert "blocked.example" in (settings.blocklist_path.read_text())

    HITS.clear()
    events = [e async for e in pipeline.run(q, settings)]
    assert HITS.count("blocked.example") == 0  # skipped, not re-requested
    r = next(e for e in events if e["type"] == "result" and "blocked.example" in e["url"])
    assert r["status"] == "check_yourself" and "seen" in r["detail"]

    HITS.clear()
    settings.recheck_blocked = True
    _ = [e async for e in pipeline.run(q, settings)]
    assert HITS.count("blocked.example") == 1


async def test_direct_urls_without_key(settings):
    settings.serpapi_key = None
    events = [e async for e in pipeline.run(Query("Dr Martens 1460 vegan", "12", "brown"), settings,
                                             urls=["https://bigretail.example/1460-vegan-brown.html"])]
    assert [e["status"] for e in events if e["type"] == "result"] == ["in_stock"]


async def test_missing_key(settings):
    settings.serpapi_key = None
    events = [e async for e in pipeline.run(Query("x boots", "12"), settings)]
    assert events[0]["type"] == "error"
