"""Command line: sizefinder "Dr Martens 1460 vegan boots" --size 12 --colour brown"""
from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys

from .config import Settings
from .matching import normalize_department
from .models import Query
from .pipeline import run

ICON = {"in_stock": "✅ IN STOCK", "out_of_stock": "❌ sold out", "size_not_listed": "➖ no size",
        "not_found": "· not here", "check_yourself": "👀 check", "unknown": "? unknown", "error": "! error"}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="sizefinder", description=__doc__)
    p.add_argument("product", nargs="?", help='e.g. "Dr Martens 1460 vegan boots"')
    p.add_argument("--size", "-s", help='e.g. 12 or "UK 12"')
    p.add_argument("--colour", "--color", "-c")
    p.add_argument("--for", dest="dept", metavar="WHO",
                   help="men, women or kids (default: worked out from the product text, else any)")
    p.add_argument("--country", default=None, help="Google country code, default uk")
    p.add_argument("--url", action="append", dest="urls", help="check this product page instead of searching (repeatable)")
    p.add_argument("--all", action="store_true", help="also list shops that don't have it")
    p.add_argument("--no-browser", action="store_true",
                   help="don't open pages in Edge/Chrome to check the size picker (faster, fewer answers)")
    p.add_argument("--show-browser", action="store_true", help="show the browser window while it checks (for troubleshooting)")
    p.add_argument("--recheck-blocked", action="store_true",
                   help="try shops again even if they refused automated checks in the last 7 days")
    p.add_argument("--serve", action="store_true", help="start the web UI instead")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.WARNING, format="%(levelname)s %(message)s")
    if a.serve:
        import uvicorn
        uvicorn.run("sizefinder.web:app", host="127.0.0.1", port=a.port)
        return
    if not a.product or not a.size:
        p.error("product and --size are required (or use --serve)")

    s = Settings.from_env()
    if a.no_browser:
        s.use_browser = "off"
    if a.show_browser:
        os.environ["SIZEFINDER_SHOW_BROWSER"] = "1"
    s.recheck_blocked = a.recheck_blocked
    dept = normalize_department(a.dept) if a.dept else normalize_department(a.product)
    if a.dept and not dept:
        p.error("--for must be men, women or kids")
    q = Query(a.product, a.size, a.colour, a.country or s.country, dept)
    asyncio.run(_print(q, s, a.urls, a.all))


async def _print(q: Query, s: Settings, urls, show_all: bool) -> None:
    found = checked = 0
    check_yourself: list[dict] = []
    async for ev in run(q, s, urls):
        t = ev["type"]
        if t == "status":
            print(ev["message"], file=sys.stderr)
        elif t == "error":
            print("Error:", ev["message"], file=sys.stderr)
            sys.exit(2)
        elif t == "candidates":
            print(f"Checking {len(ev['shops'])} shops ({ev['count']} links)…\n", file=sys.stderr)
        elif t == "result":
            checked += 1
            if ev["status"] == "in_stock":
                found += 1
            if ev["status"] == "check_yourself":
                check_yourself.append(ev)
                continue
            if show_all or ev["status"] in ("in_stock", "unknown"):
                price = f"  {ev['price']}" if ev.get("price") else ""
                print(f"{ICON[ev['status']]:<12} {ev['shop'][:28]:<28}{price}\n"
                      f"             {ev['title'][:80]}\n"
                      f"             {ev['url']}\n"
                      f"             {ev['detail']} [{ev['method'] or '-'}]\n")
    if check_yourself:
        print(f"👀 Check these yourself - the shops don't allow automated checks:\n")
        for ev in check_yourself:
            price = f"  {ev['price']}" if ev.get("price") else ""
            print(f"   {ev['shop'][:40]}{price}\n   {ev['url']}\n")
    print(f"{found} in stock, {len(check_yourself)} to check yourself, "
          f"out of {checked} listings.", file=sys.stderr)


if __name__ == "__main__":
    main()
