"""Fallback for pages without machine-readable stock data: ask Claude to read the page.

Only used when ANTHROPIC_API_KEY (or an `ant auth login` profile) is configured.
"""
from __future__ import annotations

import json
import logging
import re

from bs4 import BeautifulSoup

from ..matching import DEPT_LABEL, parse_sizes
from ..models import Query

log = logging.getLogger(__name__)

MAX_DIGEST_CHARS = 60_000

SCHEMA = {
    "type": "object",
    "properties": {
        "is_product_page": {"type": "boolean"},
        "product_title": {"type": "string"},
        "matches_product": {"type": "boolean", "description": "Is this the product the shopper asked for (ignoring colour and size)?"},
        "colour_on_page": {"type": "string", "description": "Colour of the product shown, or empty string"},
        "colour_matches": {"type": "string", "enum": ["yes", "no", "unclear"]},
        "department_matches": {"type": "string", "enum": ["yes", "no", "unclear"],
                               "description": "Is the product for the requested department (men's/women's/children's)? 'yes' if none was requested or it is unisex"},
        "size_status": {"type": "string", "enum": ["in_stock", "out_of_stock", "not_offered", "unknown"]},
        "sizes_in_stock": {"type": "array", "items": {"type": "string"}},
        "price": {"type": "string", "description": "Price with currency, or empty string"},
        "evidence": {"type": "string", "description": "One short sentence citing what on the page shows this"},
    },
    "required": ["is_product_page", "product_title", "matches_product", "colour_on_page", "colour_matches",
                 "department_matches", "size_status", "sizes_in_stock", "price", "evidence"],
    "additionalProperties": False,
}

SYSTEM = (
    "You check online shop product pages for a shopper. You get a digest of one page: its title, "
    "the elements that look like a size picker (with their classes and disabled/aria attributes), "
    "embedded data scripts that mention sizes, and the visible text. Decide whether the requested size "
    "is purchasable right now. Size buttons that are disabled, crossed out, greyed, or carry classes or "
    "attributes such as 'unavailable', 'out-of-stock', 'sold-out', 'disabled' or 'notify me' mean that "
    "size is out of stock. Only answer in_stock when the page actually shows that size as selectable or "
    "the data marks it available; when the evidence is missing or ambiguous, answer unknown. "
    "Unless the shopper names a size system, treat a bare shoe size as UK sizing, and a UK size can be "
    "listed alongside EU/US equivalents. If the shopper asks for men's, women's or children's, a product "
    "clearly made for a different group does not match; unisex products match men's and women's, and a "
    "children's size picker (e.g. 'junior' or 'kids' sizes) is not an adult size."
)


def _attrs(tag) -> str:
    keep = []
    for k, v in tag.attrs.items():
        if k in ("class", "disabled", "aria-disabled", "aria-label", "title", "value", "data-available",
                 "data-stock", "data-value", "data-size") or k.startswith("data-") and len(keep) < 6:
            v = " ".join(v) if isinstance(v, list) else v
            keep.append(f'{k}="{str(v)[:80]}"')
    return " ".join(keep)


def page_digest(html: str) -> tuple[str, bool]:
    soup = BeautifulSoup(html, "html.parser")
    parts: list[str] = []
    title = soup.title.get_text(strip=True) if soup.title else ""
    h1 = soup.find("h1")
    parts.append(f"TITLE: {title}\nH1: {h1.get_text(' ', strip=True) if h1 else ''}")

    # 1. size picker candidates
    picks = []
    for tag in soup.find_all(["button", "option", "li", "label", "input", "a", "span", "div"]):
        text = tag.get_text(" ", strip=True)
        attr_blob = " ".join(str(v) for v in tag.attrs.values()).lower()
        if (text and len(text) <= 24 and parse_sizes(text)) or ("size" in attr_blob and len(text) <= 24):
            if tag.find(["button", "option", "li", "label", "input"]):  # skip wrappers
                continue
            picks.append(f"<{tag.name} {_attrs(tag)}>{text}</{tag.name}>")
        if len(picks) >= 300:
            break
    parts.append("SIZE PICKER CANDIDATES:\n" + "\n".join(picks))

    # 2. data scripts mentioning sizes / stock
    blobs = []
    for s in soup.find_all("script"):
        raw = s.string or ""
        low = raw.lower()
        if "size" in low and any(k in low for k in ("stock", "available", "inventory", "sold")):
            blobs.append(re.sub(r"\s+", " ", raw)[:12_000])
    parts.append("DATA SCRIPTS:\n" + "\n---\n".join(blobs[:4]))

    # 3. visible text
    for t in soup(["script", "style", "noscript", "svg", "header", "footer", "nav"]):
        t.decompose()
    text = re.sub(r"\n\s*\n+", "\n", soup.get_text("\n", strip=True))
    parts.append("VISIBLE TEXT:\n" + text)

    digest = "\n\n".join(parts)
    truncated = len(digest) > MAX_DIGEST_CHARS
    return digest[:MAX_DIGEST_CHARS], truncated


class AIReader:
    def __init__(self, model: str):
        import anthropic  # optional dependency
        self._anthropic = anthropic
        self.client = anthropic.AsyncAnthropic()
        self.model = model

    async def read(self, html: str, url: str, q: Query) -> dict | None:
        digest, truncated = page_digest(html)
        ask = (
            f"Shopper wants: {q.product}\nFor: {DEPT_LABEL.get(q.department, 'anyone')}\n"
            f"Colour: {q.colour or 'any'}\nSize: {q.size}\nPage URL: {url}\n"
            + ("(The digest below was cut short at the size limit.)\n" if truncated else "")
            + "\n<page_digest>\n" + digest + "\n</page_digest>"
        )
        a = self._anthropic
        try:
            resp = await self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=SYSTEM,
                messages=[{"role": "user", "content": ask}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except a.RateLimitError as e:
            log.warning("AI read rate limited for %s: %s", url, e)
            return None
        except a.APIStatusError as e:
            log.warning("AI read failed for %s: %s %s", url, e.status_code, e.message)
            return None
        except a.APIConnectionError as e:
            log.warning("AI read connection error for %s: %s", url, e)
            return None
        if resp.stop_reason in ("refusal", "max_tokens"):
            log.warning("AI read stopped (%s) for %s", resp.stop_reason, url)
            return None
        text = "".join(b.text for b in resp.content if b.type == "text")
        try:
            return json.loads(text)
        except ValueError:
            log.warning("AI read returned invalid JSON for %s", url)
            return None
