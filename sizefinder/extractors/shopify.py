"""Shopify stores expose clean JSON for every product: /products/<handle>.js."""
from __future__ import annotations

import re
from urllib.parse import urlparse

import httpx

from ..fetch import get_json
from ..models import Variant
from . import ProductInfo

_HANDLE = re.compile(r"/products/([^/?#]+)")


def is_shopify(html: str) -> bool:
    h = html[:200_000]
    return "cdn.shopify.com" in h or "Shopify.shop" in h or "shopify-section" in h


def origin(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def handle_from_url(url: str) -> str | None:
    m = _HANDLE.search(urlparse(url).path)
    return m.group(1) if m else None


def _money(cents) -> str | None:
    try:
        return f"{int(cents) / 100:.2f}"
    except (TypeError, ValueError):
        return None


def parse_product_js(data: dict, base: str) -> ProductInfo:
    names = []
    for o in data.get("options") or []:
        names.append((o.get("name") if isinstance(o, dict) else str(o)).lower())
    size_i = next((i for i, n in enumerate(names) if "size" in n), None)
    col_i = next((i for i, n in enumerate(names) if "colo" in n), None)
    if size_i is None and len(names) == 1 and col_i is None:
        size_i = 0

    variants = []
    for v in data.get("variants", []):
        opts = v.get("options") or [v.get(f"option{i}") for i in (1, 2, 3)]
        size = opts[size_i] if size_i is not None and size_i < len(opts) else v.get("public_title") or v.get("title")
        colour = opts[col_i] if col_i is not None and col_i < len(opts) else None
        variants.append(Variant(size=size, colour=colour, available=v.get("available"),
                                price=_money(v.get("price")), label=v.get("title", "")))
    handle = data.get("handle", "")
    tags = data.get("tags") or []
    return ProductInfo(
        url=f"{base}/products/{handle}",
        title=data.get("title", ""),
        method="shopify",
        variants=variants,
        extra_text=" ".join([data.get("vendor") or "", handle.replace("-", " ")] + [t for t in tags if isinstance(t, str)]),
        available=data.get("available"),
        price=_money(data.get("price")),
    )


async def product(client: httpx.AsyncClient, base: str, handle: str) -> ProductInfo | None:
    data = await get_json(client, f"{base}/products/{handle}.js")
    if not isinstance(data, dict) or "variants" not in data:
        return None
    return parse_product_js(data, base)


async def search_handles(client: httpx.AsyncClient, base: str, text: str, limit: int = 10) -> list[tuple[str, str]]:
    """Use the store's own predictive search. Returns [(handle, title)]."""
    data = await get_json(client, f"{base}/search/suggest.json", params={
        "q": text, "resources[type]": "product", "resources[limit]": str(limit),
        "resources[options][unavailable_products]": "last",
    })
    try:
        prods = data["resources"]["results"]["products"]
    except (TypeError, KeyError):
        return []
    return [(p["handle"], p.get("title", "")) for p in prods if p.get("handle")]
