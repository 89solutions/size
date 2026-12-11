"""Open a product page in a real browser and check the size picker.

Used for shops that let us in but only show stock once the page's scripts run.
Steps for each page:
  1. load it (images/fonts skipped for speed) and accept the cookie banner
  2. find the size picker: a <select> or a row of buttons / swatches / radios
  3. read whether the wanted size is greyed out, crossed out, disabled or "sold out"
  4. if the page doesn't mark availability, select the size and see whether
     "Add to bag" is usable or an out-of-stock message appears

The browser is the Edge or Chrome already on the computer when there is one,
otherwise Playwright's own Chromium. It is a normal browser: shops that refuse
automated visitors will refuse it too, and we report those as "check yourself".
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
from dataclasses import dataclass, field

from .fetch import Page, looks_blocked
from .matching import parse_sizes, size_matches
from .models import Query, Stock

log = logging.getLogger(__name__)

PAGE_TIMEOUT_MS = 30_000
MAX_WAIT_MS = 6_000        # longest we wait for a size picker to appear
POLL_MS = 500
SETTLE_AFTER_FOUND_MS = 700  # let stock flags arrive after the sizes are drawn
AFTER_CLICK_MS = 1_500     # time for the page to react to selecting a size

# Signs that a single size option can't be bought. Matched against the option's
# text, classes and data-/aria- attributes.
UNAVAILABLE_RE = re.compile(
    r"sold[\s_-]?out|out[\s_-]?of[\s_-]?stock|\boos\b|unavailable|not[\s_-]?available|no[\s_-]?stock|"
    r"notify|email[\s_-]?me|disabled|\bstrike|crossed|"
    r"available=false|instock=false|in-stock=false|stock=0\b|availability=out",
    re.I,
)
SIZE_HINT_RE = re.compile(r"size|sizing|\bsz\b", re.I)
NOT_SIZE_RE = re.compile(r"\bqty\b|quantity|pagination|\bpage\b|rating|\bstars?\b|review|\bprice\b|carousel", re.I)
CLICK_PREFERENCE = {"BUTTON": 0, "INPUT": 1, "LABEL": 2, "A": 3, "LI": 4}
MONEY_RE = re.compile(r"[£$€%]|\b(gbp|usd|eur)\b", re.I)

COOKIE_BUTTONS = [
    "#onetrust-accept-btn-handler",
    "#CybotCookiebotDialogBodyLevelButtonLevelOptinAllowAll",
    "button#accept-cookies",
    "button:has-text('Accept all')",
    "button:has-text('Accept All')",
    "button:has-text('Allow all')",
    "button:has-text('Accept cookies')",
    "button:has-text('I agree')",
    "button:has-text('Accept')",
    "button:has-text('Got it')",
]

# Collect everything that might be a size option. Each element gets a
# data-sf-id so Python can click it later.
_COLLECT_JS = r"""
() => {
  const out = [];
  let n = 0;
  const mark = el => { const id = 'sf' + (n++); el.setAttribute('data-sf-id', id); return id; };
  const shown = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
                        return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const attrs = el => Array.from(el.attributes)
      .filter(a => a.name.startsWith('data-') && !a.name.startsWith('data-sf') || a.name.startsWith('aria-') || a.name === 'title')
      .map(a => a.name + '=' + a.value).join(' ').slice(0, 300);
  const cls = el => (typeof el.className === 'string' ? el.className : '');

  document.querySelectorAll('select').forEach(sel => {
    const lab = sel.labels && sel.labels[0] ? sel.labels[0].innerText : '';
    const hint = [sel.name, sel.id, sel.getAttribute('aria-label') || '', lab, cls(sel)].join(' ');
    const id = mark(sel);
    for (const o of sel.options) {
      out.push({group: 'select:' + id, kind: 'option', tag: 'OPTION', id, value: o.value, text: (o.text || '').trim(),
                hint, disabled: o.disabled, cls: cls(o), attrs: attrs(o), struck: false, faded: false});
    }
  });

  const q = 'button, a, li, label, [role=option], [role=radio], [role=button], input[type=radio], span, div';
  document.querySelectorAll(q).forEach(el => {
    if (el.closest('select, nav, footer, header')) return;
    let text, input = null;
    if (el.tagName === 'INPUT') {
      input = el;
      const lab = el.labels && el.labels[0];
      text = (lab ? lab.innerText : '') || el.value || el.getAttribute('aria-label') || '';
    } else {
      text = el.innerText || el.getAttribute('aria-label') || '';
      if (!shown(el)) return;
      if (el.matches('span, div') && el.querySelector('button, a, li, label, input')) return;  // wrapper
      input = el.querySelector('input[type=radio]');
    }
    text = text.trim();
    if (!text || text.length > 30 || el.children.length > 4) return;
    // Group options by their grandparent *element* (not its classes, which can
    // change per option, e.g. "is-selected" or "sold-out" on a wrapper <li>).
    const p = el.parentElement, gp = (p && p.parentElement) || p || el;
    if (!gp.dataset.sfg) gp.dataset.sfg = 'g' + (n++);
    const ggp = gp.parentElement;
    // Hidden radio inputs are styled invisible on purpose: judge them by their label.
    const look = (el.tagName === 'INPUT' && el.labels && el.labels[0]) || el;
    const s = getComputedStyle(look);
    out.push({
      group: gp.dataset.sfg, kind: el.tagName === 'INPUT' ? 'radio' : 'click', tag: el.tagName, id: mark(el), value: '', text,
      hint: [cls(gp), ggp ? cls(ggp) : '', gp.getAttribute('aria-label') || '', gp.id || '',
             (gp.previousElementSibling ? (gp.previousElementSibling.innerText || '').slice(0, 40) : '')].join(' '),
      disabled: !!(el.disabled || el.getAttribute('aria-disabled') === 'true' || (input && input.disabled)),
      cls: cls(el) + ' ' + (p && p !== gp ? cls(p) : '') + (input ? ' ' + cls(input) : ''),
      attrs: attrs(el) + (input ? ' ' + attrs(input) : ''),
      struck: s.textDecorationLine.includes('line-through'),
      faded: parseFloat(s.opacity) < 0.5 || s.cursor === 'not-allowed',
    });
  });
  return out;
}
"""

_BUY_BUTTON_JS = r"""
() => {
  const buy = /add to (bag|basket|cart|trolley)|add to shopping|buy now|buy it now/i;
  const oos = /sold out|out of stock|notify me|email me|unavailable/i;
  return [...document.querySelectorAll('button, input[type=submit], [role=button]')].filter(b => {
    const r = b.getBoundingClientRect(); if (!(r.width > 0 && r.height > 0)) return false;
    const t = (b.innerText || b.value || '').trim();
    return t.length < 50 && (buy.test(t) || oos.test(t));
  }).slice(0, 6).map(b => ({
    text: (b.innerText || b.value || '').trim(),
    disabled: !!(b.disabled || b.getAttribute('aria-disabled') === 'true' || /\bdisabled\b/i.test(b.className)),
  }));
}
"""

_OOS_MESSAGES_JS = r"""
() => {
  const oos = /\b(sold out|out of stock|notify me|email me when|currently unavailable|no longer available)\b/i;
  let n = 0;
  document.querySelectorAll('p, span, div, strong, em, small, button').forEach(e => {
    if (e.children.length) return;
    const t = e.innerText || '';
    if (t.length < 90 && oos.test(t)) { const r = e.getBoundingClientRect(); if (r.width > 0 && r.height > 0) n++; }
  });
  return n;
}
"""

_TITLE_JS = "() => [document.title, (document.querySelector('h1') || {}).innerText || ''].join(' | ')"


def browser_available() -> bool:
    try:
        import playwright.async_api  # noqa: F401
        return True
    except ImportError:
        return False


@dataclass
class BrowserOutcome:
    url: str
    status: Stock | None = None          # None = couldn't decide
    detail: str = ""
    title: str = ""
    sizes_in_stock: list[str] = field(default_factory=list)
    sizes_seen: list[str] = field(default_factory=list)
    html: str = ""                       # rendered page, for the AI reader
    blocked: bool = False


# Attributes that *name* a sold-out state but say it is off, e.g. aria-disabled=false.
_FALSY_ATTR_RE = re.compile(
    r"\S*(disabled|sold[_-]?out|out[_-]?of[_-]?stock|unavailable|oos)=(false|0|no)(?=\s|$)", re.I)


def _meta_signals(o: dict) -> set[str]:
    """Sold-out hints from classes and data-/aria- attributes."""
    attrs = _FALSY_ATTR_RE.sub("", o["attrs"])
    return {m.group(0).lower() for m in UNAVAILABLE_RE.finditer(f"{o['cls']} {attrs}")}


def mark_unavailable(group: list[dict]) -> None:
    """Set o["unavailable"] on each option of one picker.

    Hard signals (disabled, struck through, faded, "sold out" in the visible
    text) always count. Class/attribute hints only count when they differ between
    sizes: a template that puts data-soldout-text="Sold out" on every button tells
    us nothing.
    """
    metas = [_meta_signals(o) for o in group]
    common = set.intersection(*metas) if metas else set()
    for o, meta in zip(group, metas):
        o["unavailable"] = bool(o["disabled"] or o["struck"] or o["faded"]
                                or UNAVAILABLE_RE.search(o["text"]) or (meta - common))


def _unavailable(o: dict) -> bool:
    return o.get("unavailable", False)


def _is_consecutive_from_one(values: list[str]) -> bool:
    try:
        nums = [float(v) for v in values]
    except ValueError:
        return False
    return len(nums) >= 3 and nums == [float(i) for i in range(1, len(nums) + 1)]


def pick_size_group(options: list[dict]) -> list[dict]:
    """Choose the set of elements that is most likely the size picker."""
    groups: dict[str, list[dict]] = {}
    for o in options:
        if MONEY_RE.search(o["text"]) or NOT_SIZE_RE.search(o["hint"]) and not SIZE_HINT_RE.search(o["hint"]):
            continue
        if not parse_sizes(o["text"]):
            continue
        groups.setdefault(o["group"], []).append(o)

    best, best_score = [], 0.0
    for items in groups.values():
        # A <li> and the <button> inside it share a size text: merge them, keep the
        # most clickable element and the union of their sold-out signals.
        by_text: dict[str, dict] = {}
        for o in items:
            key = o["text"].lower()
            if key not in by_text:
                by_text[key] = dict(o)
                continue
            m = by_text[key]
            for f in ("disabled", "struck", "faded"):
                m[f] = m[f] or o[f]
            m["cls"] += " " + o["cls"]
            m["attrs"] += " " + o["attrs"]
            if CLICK_PREFERENCE.get(o.get("tag"), 9) < CLICK_PREFERENCE.get(m.get("tag"), 9):
                m.update(id=o["id"], kind=o["kind"], tag=o.get("tag"))
        uniq = list(by_text.values())
        hinted = any(SIZE_HINT_RE.search(o["hint"] + " " + o["cls"] + " " + o["attrs"]) for o in uniq)
        if len(uniq) < 2 or (len(uniq) < 3 and not hinted):
            continue
        values = [parse_sizes(o["text"])[0].value for o in uniq]
        if not hinted and _is_consecutive_from_one(values):  # pagination, quantity 1..10
            continue
        score = len(uniq) + (10 if hinted else 0) + (2 if uniq[0]["kind"] == "option" else 0)
        if score > best_score:
            best, best_score = uniq, score
    mark_unavailable(best)
    return best


def judge_options(group: list[dict], q: Query) -> tuple[Stock | None, list[dict], str]:
    """Decide from the picker alone. Returns (status or None if a click is needed, matches, detail)."""
    if not group:
        return None, [], ""
    matches = [o for o in group if size_matches(q.size, o["text"])]
    if not matches:
        return Stock.SIZE_NOT_LISTED, [], "size not offered in the size picker"
    page_marks_stock = any(_unavailable(o) for o in group)
    free = [o for o in matches if not _unavailable(o)]
    if not free:
        return Stock.OUT_OF_STOCK, matches, f"size {matches[0]['text']} is greyed out / marked sold out"
    if page_marks_stock:
        return Stock.IN_STOCK, free, f"size {free[0]['text']} is selectable (other sizes are marked unavailable)"
    return None, free, ""


class BrowserChecker:
    def __init__(self, concurrency: int = 3, headless: bool | None = None, executable_path: str | None = None):
        self._sem = asyncio.Semaphore(concurrency)
        self.headless = headless if headless is not None else os.environ.get("SIZEFINDER_SHOW_BROWSER") != "1"
        self.executable_path = executable_path or os.environ.get("SIZEFINDER_BROWSER_PATH") or None
        self._pw = None
        self._browser = None
        self._start_lock = asyncio.Lock()
        self.unavailable_reason: str | None = None
        self.engine = ""

    async def _start(self) -> bool:
        async with self._start_lock:
            if self._browser or self.unavailable_reason:
                return self._browser is not None
            try:
                from playwright.async_api import async_playwright
            except ImportError:
                self.unavailable_reason = "playwright is not installed"
                return False
            try:
                self._pw = await async_playwright().start()
            except NotImplementedError:
                self.unavailable_reason = "this Python event loop can't start a browser"
                return False
            attempts = ([("custom", {"executable_path": self.executable_path})] if self.executable_path else []) + [
                ("Edge", {"channel": "msedge"}), ("Chrome", {"channel": "chrome"}), ("Chromium", {})]
            for name, kw in attempts:
                try:
                    self._browser = await self._pw.chromium.launch(headless=self.headless, **kw)
                    self.engine = name
                    log.info("browser checker using %s", name)
                    return True
                except Exception as e:
                    log.debug("could not launch %s: %s", name, e)
            self.unavailable_reason = "no Edge, Chrome or Chromium could be started"
            return False

    async def close(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    async def check(self, url: str, q: Query) -> BrowserOutcome | None:
        """None if no browser is available; otherwise what the page showed."""
        if not await self._start():
            return None
        async with self._sem:
            ctx = await self._browser.new_context(locale="en-GB", viewport={"width": 1280, "height": 1600})
            try:
                return await self._check(ctx, url, q)
            except Exception as e:
                log.debug("browser check of %s failed", url, exc_info=True)
                return BrowserOutcome(url, None, f"browser couldn't read the page ({type(e).__name__})")
            finally:
                await ctx.close()

    async def _check(self, ctx, url: str, q: Query) -> BrowserOutcome:
        await ctx.route("**/*", lambda route: route.abort()
                        if route.request.resource_type in ("image", "media", "font") else route.continue_())
        page = await ctx.new_page()
        resp = await page.goto(url, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT_MS)
        status = resp.status if resp else 200
        try:
            await page.wait_for_load_state("load", timeout=8_000)
        except Exception:
            pass
        html = await page.content()
        out = BrowserOutcome(page.url, html=html, title=await page.evaluate(_TITLE_JS))
        if looks_blocked(Page(page.url, status, html)):
            out.blocked = True
            out.detail = "shop doesn't allow automated checks"
            return out

        await self._accept_cookies(page)
        group = await self._wait_for_sizes(page)
        out.sizes_seen = [o["text"] for o in group]
        if any(map(_unavailable, group)):
            out.sizes_in_stock = [o["text"] for o in group if not _unavailable(o)]
        if not group:
            out.detail = "no size picker found on the page"
            return out

        status_, matches, detail = judge_options(group, q)
        if status_ is not None:
            out.status, out.detail = status_, detail
            return out

        # The picker doesn't mark stock: select the size and watch the page react.
        target = matches[0]
        before = await page.evaluate(_OOS_MESSAGES_JS)
        try:
            await self._select(page, target)
        except Exception as e:
            out.detail = f"couldn't select size {target['text']} ({type(e).__name__})"
            return out
        await page.wait_for_timeout(AFTER_CLICK_MS)
        out.html = await page.content()
        buttons = await page.evaluate(_BUY_BUTTON_JS)
        after = await page.evaluate(_OOS_MESSAGES_JS)
        out.status, out.detail = self._read_reaction(buttons, before, after, target["text"])
        return out

    @staticmethod
    def _read_reaction(buttons: list[dict], before: int, after: int, size: str) -> tuple[Stock | None, str]:
        buy = [b for b in buttons if re.search(r"add to|buy", b["text"], re.I)]
        oos_btn = [b for b in buttons if UNAVAILABLE_RE.search(b["text"])]
        if any(not b["disabled"] and not UNAVAILABLE_RE.search(b["text"]) for b in buy) and after <= before:
            return Stock.IN_STOCK, f"selected size {size}: 'Add to bag' is available"
        if oos_btn or (buy and all(b["disabled"] for b in buy)) or after > before:
            return Stock.OUT_OF_STOCK, f"selected size {size}: the shop shows it as unavailable"
        return None, f"selected size {size} but the page didn't show whether it can be bought"

    @staticmethod
    async def _wait_for_sizes(page) -> list[dict]:
        """Poll until a size picker shows up (or give up), then read it once more."""
        waited = 0
        while True:
            group = pick_size_group(await page.evaluate(_COLLECT_JS))
            if group or waited >= MAX_WAIT_MS:
                break
            await page.wait_for_timeout(POLL_MS)
            waited += POLL_MS
        if group:
            await page.wait_for_timeout(SETTLE_AFTER_FOUND_MS)
            group = pick_size_group(await page.evaluate(_COLLECT_JS)) or group
        return group

    @staticmethod
    async def _accept_cookies(page) -> None:
        for sel in COOKIE_BUTTONS:
            try:
                loc = page.locator(sel).first
                if await loc.is_visible(timeout=300):
                    await loc.click(timeout=1_500)
                    await page.wait_for_timeout(500)
                    return
            except Exception:
                continue

    @staticmethod
    async def _select(page, o: dict) -> None:
        loc = page.locator(f"[data-sf-id='{o['id']}']")
        if o["kind"] == "option":
            await loc.select_option(value=o["value"] or None, label=None if o["value"] else o["text"], timeout=3_000)
        elif o["kind"] == "radio":
            await loc.check(force=True, timeout=3_000)
        else:
            await loc.click(timeout=3_000)
