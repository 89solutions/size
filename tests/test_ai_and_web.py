from fastapi.testclient import TestClient

from sizefinder.checker import _from_ai
from sizefinder.extractors.ai import page_digest
from sizefinder.models import Query, Stock
from sizefinder.web import app

HTML = """<html><head><title>1460 Vegan Boots</title><script>var x = 1;</script></head><body>
<h1>Dr. Martens 1460 Vegan</h1>
<div class="sizes"><button class="size-btn">UK 11</button>
<button class="size-btn is-unavailable" aria-disabled="true">UK 12</button></div>
<p>Free delivery</p></body></html>"""


def test_digest_keeps_size_buttons_and_state():
    d, truncated = page_digest(HTML)
    assert not truncated
    assert 'aria-disabled="true"' in d and "UK 12" in d and "Free delivery" in d


def test_ai_answer_mapping():
    q = Query("Dr Martens 1460 vegan", "12", "brown")
    base = {"is_product_page": True, "product_title": "1460", "matches_product": True, "colour_on_page": "Brown",
            "colour_matches": "yes", "size_status": "out_of_stock", "sizes_in_stock": ["UK 11"], "price": "£150",
            "evidence": "UK 12 button disabled"}
    assert _from_ai(base, "u", "s", q).status is Stock.OUT_OF_STOCK
    assert _from_ai({**base, "colour_matches": "no", "size_status": "in_stock"}, "u", "s", q).status is Stock.NOT_FOUND


def test_web_index_and_missing_key(monkeypatch):
    monkeypatch.delenv("SERPAPI_KEY", raising=False)
    monkeypatch.chdir("/")  # don't pick up a local .env
    c = TestClient(app)
    assert "Size Finder" in c.get("/").text
    r = c.get("/api/search", params={"product": "boots", "size": "12"})
    assert "SERPAPI_KEY is not set" in r.text


def test_dotenv_windows_quirks(tmp_path, monkeypatch):
    from sizefinder.config import _load_dotenv
    monkeypatch.delenv("SERPAPI_KEY", raising=False)
    f = tmp_path / ".env.txt"
    f.write_bytes("﻿serpapi_key = \"abc123\" \r\n# comment\r\n".encode("utf-8"))
    _load_dotenv([f])
    import os
    assert os.environ["SERPAPI_KEY"] == "abc123"
