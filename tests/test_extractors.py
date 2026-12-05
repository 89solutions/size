import json

from sizefinder.checker import evaluate
from sizefinder.extractors import shopify, structured
from sizefinder.models import Query, Stock

Q = Query("Dr Martens 1460 vegan boots", "12", "brown")


def ld(obj):
    return f'<html><head><title>x</title><script type="application/ld+json">{json.dumps(obj)}</script></head></html>'


def test_jsonld_product_group():
    html = ld({
        "@context": "https://schema.org", "@type": "ProductGroup", "name": "1460 Vegan Boots",
        "hasVariant": [
            {"@type": "Product", "size": "UK 11", "color": "Brown",
             "offers": {"@type": "Offer", "price": "159", "priceCurrency": "GBP", "availability": "https://schema.org/InStock"}},
            {"@type": "Product", "size": "UK 12", "color": "Brown",
             "offers": {"@type": "Offer", "price": "159", "priceCurrency": "GBP", "availability": "https://schema.org/InStock"}},
            {"@type": "Product", "size": "UK 12", "color": "Black",
             "offers": {"@type": "Offer", "price": "159", "priceCurrency": "GBP", "availability": "https://schema.org/OutOfStock"}},
        ]})
    info = structured.from_jsonld(html, "https://shop.example/p/1460-vegan")
    r = evaluate(info, Q, "shop")
    assert r.status is Stock.IN_STOCK and r.colour_confirmed and r.price == "GBP 159"


def test_jsonld_offer_per_size_sold_out():
    html = ld({"@graph": [{"@type": "Product", "name": "Dr Martens 1460 Vegan Boot Brown", "offers": [
        {"@type": "Offer", "name": "UK 11", "availability": "InStock", "price": 150, "priceCurrency": "GBP"},
        {"@type": "Offer", "name": "UK 12", "availability": "OutOfStock", "price": 150, "priceCurrency": "GBP"},
    ]}]})
    r = evaluate(structured.from_jsonld(html, "https://s/x"), Q, "s")
    assert r.status is Stock.OUT_OF_STOCK
    assert r.sizes_in_stock == ["UK 11"]


def test_jsonld_without_sizes_is_unknown():
    html = ld({"@type": "Product", "name": "Dr Martens 1460 Vegan Brown",
               "offers": {"@type": "Offer", "availability": "InStock", "price": 150}})
    info = structured.from_jsonld(html, "https://s/x")
    assert info.variants == []
    assert evaluate(info, Q, "s").status is Stock.UNKNOWN


def test_wrong_colour_listing():
    html = ld({"@type": "Product", "name": "Dr Martens 1460 Vegan Black", "offers": [
        {"@type": "Offer", "name": "UK 12", "availability": "InStock"}]})
    assert evaluate(structured.from_jsonld(html, "https://s/x"), Q, "s").status is Stock.NOT_FOUND


def test_woocommerce():
    variations = [
        {"attributes": {"attribute_pa_size": "uk-12"}, "is_in_stock": True, "display_price": 149},
        {"attributes": {"attribute_pa_size": "uk-11"}, "is_in_stock": False, "display_price": 149},
    ]
    attr = json.dumps(variations).replace('"', "&quot;")
    html = f'<title>Dr Martens 1460 Vegan Brown</title><form class="variations_form" data-product_variations="{attr}">'
    info = structured.from_woocommerce(html, "https://w/p")
    assert evaluate(info, Q, "w").status is Stock.IN_STOCK


def test_shopify_product_js():
    data = {
        "title": "1460 Vegan Boot", "handle": "dr-martens-1460-vegan-boot-brown", "tags": [], "price": 15900,
        "options": [{"name": "Colour", "position": 1, "values": ["Brown"]}, {"name": "Size", "position": 2, "values": ["11", "12"]}],
        "variants": [
            {"title": "Brown / 11", "options": ["Brown", "11"], "available": True, "price": 15900},
            {"title": "Brown / 12", "options": ["Brown", "12"], "available": False, "price": 15900},
        ],
    }
    info = shopify.parse_product_js(data, "https://s.example")
    r = evaluate(info, Q, "s")
    assert r.status is Stock.OUT_OF_STOCK and r.colour_confirmed
