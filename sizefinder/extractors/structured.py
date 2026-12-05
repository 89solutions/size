"""Read machine-readable product data embedded in ordinary HTML pages.

Covers schema.org JSON-LD (used by most big retailers for Google Shopping) and
WooCommerce's variation JSON.
"""
from __future__ import annotations

import html as htmllib
import json
import re

from bs4 import BeautifulSoup

from ..matching import parse_sizes
from ..models import Variant
from . import ProductInfo

IN_STOCK = ("instock", "limitedavailability", "onlineonly", "instoreonly", "preorder", "presale", "backorder")
OUT_OF_STOCK = ("outofstock", "soldout", "discontinued")


def _availability(v) -> bool | None:
    if v is None:
        return None
    s = str(v).lower().replace("https://schema.org/", "").replace("http://schema.org/", "").replace(" ", "")
    if any(x in s for x in OUT_OF_STOCK):
        return False
    if any(x in s for x in IN_STOCK):
        return True
    return None


def _text(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, dict):
        return _text(v.get("name") or v.get("value"))
    if isinstance(v, list):
        return " / ".join(t for t in (_text(x) for x in v) if t) or None
    return str(v)


def _types(node: dict) -> set[str]:
    t = node.get("@type", [])
    return {x.lower() for x in (t if isinstance(t, list) else [t]) if isinstance(x, str)}


def _walk(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v)


def _jsonld_blocks(soup: BeautifulSoup) -> list:
    out = []
    for tag in soup.find_all("script", type=re.compile("ld\\+json", re.I)):
        raw = tag.string or tag.get_text() or ""
        try:
            out.append(json.loads(raw))
        except ValueError:
            try:  # some sites leave trailing commas / control chars
                out.append(json.loads(re.sub(r",\s*([}\]])", r"\1", raw.replace("\n", " "))))
            except ValueError:
                continue
    return out


def _props(node: dict) -> dict[str, str]:
    out = {}
    for p in node.get("additionalProperty") or []:
        if isinstance(p, dict) and p.get("name"):
            out[str(p["name"]).lower()] = _text(p.get("value")) or ""
    return out


def _offers(node: dict) -> list[dict]:
    o = node.get("offers")
    if isinstance(o, dict):
        if "offers" in o and isinstance(o["offers"], list):  # AggregateOffer
            return [x for x in o["offers"] if isinstance(x, dict)] or [o]
        return [o]
    if isinstance(o, list):
        return [x for x in o if isinstance(x, dict)]
    return []


def _price(offer: dict) -> str | None:
    p = offer.get("price") or offer.get("lowPrice")
    if p is None and isinstance(offer.get("priceSpecification"), dict):
        p = offer["priceSpecification"].get("price")
    if p is None:
        return None
    cur = offer.get("priceCurrency") or ""
    return f"{cur} {p}".strip()


def _variant_from_product(node: dict) -> Variant:
    props = _props(node)
    offers = _offers(node)
    avail = next((a for a in (_availability(o.get("availability")) for o in offers) if a is not None), None)
    size = _text(node.get("size")) or props.get("size")
    if not size:
        # fall back to sizes mentioned in the variant name / sku
        for cand in (node.get("name"), node.get("sku")):
            if cand and parse_sizes(str(cand)):
                size = str(cand)
                break
    return Variant(size=size, colour=_text(node.get("color")) or props.get("colour") or props.get("color"),
                   available=avail, price=_price(offers[0]) if offers else None,
                   label=_text(node.get("name")) or "")


def from_jsonld(html: str, url: str) -> ProductInfo | None:
    soup = BeautifulSoup(html, "html.parser")
    best: ProductInfo | None = None
    for block in _jsonld_blocks(soup):
        for node in _walk(block):
            types = _types(node)
            if "productgroup" in types or ("product" in types and node.get("hasVariant")):
                variants = [_variant_from_product(v) for v in node.get("hasVariant") or [] if isinstance(v, dict)]
                info = ProductInfo(url=url, title=_text(node.get("name")) or "", method="json-ld",
                                   variants=variants, extra_text=" ".join(filter(None, [_text(node.get("color")), _text(node.get("brand"))])))
                return info  # a ProductGroup is the richest thing we can get
            if "product" in types and best is None:
                offers = _offers(node)
                variants = []
                # Some shops list one Offer per size.
                for o in offers:
                    label = _text(o.get("size")) or _text((o.get("itemOffered") or {}).get("size")) \
                        or _text(o.get("name")) or _text(o.get("sku"))
                    if label and parse_sizes(label):
                        variants.append(Variant(size=label, colour=None,
                                                available=_availability(o.get("availability")),
                                                price=_price(o), label=label))
                avail = [a for a in (_availability(o.get("availability")) for o in offers) if a is not None]
                best = ProductInfo(
                    url=url, title=_text(node.get("name")) or "", method="json-ld",
                    variants=variants,
                    extra_text=" ".join(filter(None, [_text(node.get("color")), _text(node.get("brand"))])),
                    available=(any(avail) if avail else None),
                    price=_price(offers[0]) if offers else None,
                    note="" if variants else "page lists the product but not per-size stock",
                )
                v = _variant_from_product(node)
                if not variants and v.size:  # the page *is* a single size variant
                    best.variants = [v]
    return best


def from_woocommerce(html: str, url: str) -> ProductInfo | None:
    m = re.search(r'data-product_variations="([^"]+)"', html)
    if not m:
        return None
    try:
        data = json.loads(htmllib.unescape(m.group(1)))
    except ValueError:
        return None
    if not isinstance(data, list):
        return None
    variants = []
    for v in data:
        attrs = v.get("attributes", {})
        size = next((val for k, val in attrs.items() if "size" in k.lower()), None)
        colour = next((val for k, val in attrs.items() if "colo" in k.lower()), None)
        if size is None and len(attrs) == 1:
            size = next(iter(attrs.values()))
        variants.append(Variant(size=size, colour=colour,
                                available=bool(v.get("is_in_stock")) and v.get("is_purchasable", True),
                                price=str(v.get("display_price")) if v.get("display_price") is not None else None,
                                label=" / ".join(str(x) for x in attrs.values())))
    title_m = re.search(r"<title>(.*?)</title>", html, re.S | re.I)
    return ProductInfo(url=url, title=htmllib.unescape(title_m.group(1).strip()) if title_m else "",
                       method="woocommerce", variants=variants)
