# Size Finder

Find which shops actually have a product **in stock in your size and colour**.

```
sizefinder "Dr Martens 1460 vegan boots" --size 12 --colour brown
```

1. **Search**: asks Google (Shopping results, normal results, and Google's "all stores" list for the top products) which shops sell the product.
2. **Check every shop at once**: visits each shop concurrently and reads its stock data:
   | Shop type | How stock is read |
   |---|---|
   | Shopify stores | the store's product JSON (`/products/<handle>.js`), plus the store's own search to find colourways Google missed |
   | Most big retailers | schema.org product data embedded for Google (JSON-LD `ProductGroup` / per-size `Offer`s) |
   | WooCommerce | the variation JSON on the product form |
   | Anything else (optional) | Claude reads the page's size picker and says whether your size can be bought |
3. **Report**: results stream in as each shop finishes. Shops with your size come first, then shops where stock couldn't be confirmed, then the rest.

Choose **Men's**, **Women's** or **Children's** (or `--for men|women|kids` on the command line) to search that department. Listings clearly made for a different group are ruled out, and so are children's size options in an adult search, because a kids' UK 12 is a much smaller shoe than an adult UK 12. Unisex listings, and listings that don't say who they're for, are still checked. If you type "womens" or "kids" in the product name, the app picks that up without needing the option.

Sizes match strictly: `12` matches `12`, `UK 12` and `UK 12 / EU 47`. It doesn't match `12.5`, `EU 12`, or `US 12` when you asked for `UK 12`. Colour is checked against the variant's colour or, if there isn't one, the listing title.

## Setup

```bash
python3 -m venv .venv && . .venv/bin/activate
```

```bash
pip install -e ".[ai,dev]"
```

```bash
cp .env.example .env
```

Then fill in `.env`:

- `SERPAPI_KEY` (**required** for searching): a key from [serpapi.com](https://serpapi.com). The free tier is 100 searches a month, and one app search uses about 5 of them (Shopping, organic, and 3 "all stores" lookups). Lower `immersive_lookups` in `sizefinder/config.py` to use fewer.
- `ANTHROPIC_API_KEY` (optional): lets Claude read pages that have no machine-readable stock data. Without it, those shops show as "couldn't confirm" with a link to check by hand.

## Use

Command line:

```bash
sizefinder "Dr Martens 1460 vegan boots" --size 12 --colour brown
```

```bash
sizefinder "Dr Martens 1460 vegan boots" -s "UK 12" -c brown --all      # also list shops without it
```

```bash
sizefinder "Dr Martens 1460 vegan" -s 12 -c brown --url https://some.shop/products/1460-vegan   # skip Google, check given pages
```

Web UI:

```bash
sizefinder --serve      # then open http://127.0.0.1:8000
```

### Shops that don't allow automated checks

Some retailers refuse automated requests. Those shops appear under **Check these yourself**, with a button that opens the product page so you can pick your size there.

The app remembers each refusal for 7 days (in `blocked_shops.json`, inside a `.sizefinder` folder in your user folder) and doesn't ask that shop again in that time. Later searches go straight to the shops that answer. To try them all again, tick **Recheck shops that blocked earlier searches** in the web page, or pass `--recheck-blocked` on the command line.

### Optional: real-browser retry

Some retailers (often those behind Cloudflare) refuse plain HTTP requests. Install Playwright to retry them with a headless browser:

```bash
pip install -e ".[browser]" && playwright install chromium
```

Then pass `--browser`, or set `SIZEFINDER_BROWSER=1`.

## Tests

```bash
pytest
```

The tests run offline against fake SerpAPI responses and fake Shopify, JSON-LD, WooCommerce and blocked shops.

## Layout

```
sizefinder/
  search.py        Google search via SerpAPI -> candidate product URLs
  checker.py       per-shop logic: pick extractor, decide in-stock / sold out / not offered
  extractors/      shopify.py, structured.py (JSON-LD + WooCommerce), ai.py (Claude fallback)
  matching.py      size / colour / product-name matching
  pipeline.py      runs shops concurrently and streams results
  cli.py, web.py, static/index.html
```
