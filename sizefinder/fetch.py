"""HTTP fetching with browser-like headers and an optional headless-browser fallback."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
}


@dataclass
class Page:
    url: str          # final URL after redirects
    status: int
    text: str

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300


def make_client(timeout: float = 20.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers=HEADERS, follow_redirects=True, timeout=timeout, http2=False,
        limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
    )


async def get(client: httpx.AsyncClient, url: str, **kw) -> Page:
    r = await client.get(url, **kw)
    return Page(str(r.url), r.status_code, r.text)


async def get_json(client: httpx.AsyncClient, url: str, **kw):
    r = await client.get(url, headers={"Accept": "application/json"}, **kw)
    if r.status_code != 200:
        return None
    try:
        return r.json()
    except ValueError:
        return None


_BLOCK_PAGE_MARKERS = (
    "just a moment...", "cf-chl-", "attention required! | cloudflare", "px-captcha",
    "are you a robot", "pardon our interruption", "access to this page has been denied",
)


def looks_blocked(page: Page) -> bool:
    """True if the shop refused us (as opposed to the page simply not existing)."""
    if page.status in (401, 403, 429):
        return True
    # A real product page is big; a "you've been blocked" page is small. Don't
    # flag a normal page just because it loads reCAPTCHA for its newsletter box.
    if len(page.text) > 60_000:
        return False
    low = page.text[:20_000].lower()
    return any(m in low for m in _BLOCK_PAGE_MARKERS)


class Browser:
    """Lazily started headless Chromium used only for pages that block plain HTTP."""

    def __init__(self) -> None:
        self._pw = None
        self._browser = None

    async def get(self, url: str) -> Page | None:
        try:
            if self._browser is None:
                from playwright.async_api import async_playwright
                self._pw = await async_playwright().start()
                self._browser = await self._pw.chromium.launch()
            ctx = await self._browser.new_context(user_agent=HEADERS["User-Agent"], locale="en-GB")
            page = await ctx.new_page()
            try:
                resp = await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(2500)  # let size pickers render
                return Page(page.url, resp.status if resp else 0, await page.content())
            finally:
                await ctx.close()
        except Exception as e:  # playwright missing, navigation error, ...
            log.debug("browser fetch failed for %s: %s", url, e)
            return None

    async def close(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()
