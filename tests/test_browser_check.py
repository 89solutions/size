"""Drive a real browser against sample shop pages served from tests/fixtures/browser.

Skipped when Playwright or a browser isn't available. To point at a specific
Chromium build set SIZEFINDER_BROWSER_PATH.
"""
import asyncio
import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
import pytest

from sizefinder.browser_check import BrowserChecker, browser_available, pick_size_group
from sizefinder.checker import Context, check_shop
from sizefinder.models import Candidate, Query, Stock

FIXTURES = Path(__file__).parent / "fixtures" / "browser"
Q = Query("Dr Martens 1460 vegan boots", "12", "brown")

pytestmark = pytest.mark.skipif(not browser_available(), reason="playwright not installed")


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/blocked"):
            body = b"<html><title>Just a moment...</title><div id='cf-chl-widget'></div></html>"
            self.send_response(403)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().do_GET()

    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(FIXTURES)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture
async def checker():
    c = BrowserChecker(concurrency=2, headless=True)
    if not await c._start():
        pytest.skip(f"no browser: {c.unavailable_reason}")
    yield c
    await c.close()


@pytest.mark.parametrize("page,size,expected", [
    ("buttons_sold_out.html", "12", Stock.OUT_OF_STOCK),   # disabled + class, template noise ignored
    ("buttons_sold_out.html", "11", Stock.IN_STOCK),
    ("buttons_in_stock.html", "12", Stock.IN_STOCK),       # aria-disabled=false is not "disabled"
    ("buttons_in_stock.html", "11", Stock.OUT_OF_STOCK),   # class on the wrapper <li>
    ("js_rendered.html", "12", Stock.IN_STOCK),            # only exists after the page's script runs
    ("js_rendered.html", "13", Stock.OUT_OF_STOCK),
    ("select_click.html", "12", Stock.OUT_OF_STOCK),       # no marks: select it, button says out of stock
    ("select_click.html", "11", Stock.IN_STOCK),
    ("radios.html", "12", Stock.OUT_OF_STOCK),             # hidden radio inputs judged by their labels
    ("radios.html", "13", Stock.IN_STOCK),
    ("cookie_banner.html", "12", Stock.IN_STOCK),          # banner accepted, click enables Add to bag
    ("not_offered.html", "12", Stock.SIZE_NOT_LISTED),
])
async def test_size_picker(server, checker, page, size, expected):
    q = Query(Q.product, size, Q.colour)
    out = await checker.check(f"{server}/{page}", q)
    assert out.status is expected, out.detail


async def test_quantity_and_pagination_are_not_sizes(server, checker):
    out = await checker.check(f"{server}/select_click.html", Q)
    assert out.sizes_seen == ["UK 11", "UK 12", "UK 13"]


async def test_no_picker_is_undecided_but_returns_rendered_html(server, checker):
    out = await checker.check(f"{server}/no_picker.html", Q)
    assert out.status is None and "no size picker" in out.detail and "Call the store" in out.html


async def test_blocked_page(server, checker):
    out = await checker.check(f"{server}/blocked/p", Q)
    assert out.blocked


async def test_check_shop_uses_browser_when_page_has_no_stock_data(server, checker):
    async with httpx.AsyncClient() as client:
        ctx = Context(client, checker)
        res = await check_shop(ctx, [Candidate(f"{server}/js_rendered.html", "1460 Vegan Brown", "Shop", "£159")], Q)
        assert [(r.status, r.method) for r in res] == [(Stock.IN_STOCK, "browser")]
        assert res[0].price == "£159" and res[0].colour_confirmed

        res = await check_shop(ctx, [Candidate(f"{server}/other_product.html", "Samba", "Shop")], Q)
        assert res[0].status is Stock.NOT_FOUND


def test_pick_size_group_prefers_size_hint():
    opts = [
        {"group": "a", "kind": "click", "tag": "A", "id": "1", "value": "", "text": t, "hint": "pagination",
         "disabled": False, "cls": "", "attrs": "", "struck": False, "faded": False} for t in "1234"
    ] + [
        {"group": "b", "kind": "click", "tag": "BUTTON", "id": t, "value": "", "text": f"UK {t}", "hint": "size-list",
         "disabled": t == "9", "cls": "", "attrs": "", "struck": False, "faded": False} for t in ("8", "9")
    ]
    g = pick_size_group(opts)
    assert [o["text"] for o in g] == ["UK 8", "UK 9"]
    assert [o["unavailable"] for o in g] == [False, True]
