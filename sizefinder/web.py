"""Web UI: results stream into the page as each shop is checked (Server-Sent Events)."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, Query as Q
from fastapi.responses import HTMLResponse, StreamingResponse

from .config import Settings
from .matching import normalize_department
from .models import Query
from .pipeline import run

app = FastAPI(title="Size Finder")
INDEX = Path(__file__).parent / "static" / "index.html"


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX.read_text()


@app.get("/api/search")
async def api_search(
    product: str = Q(..., min_length=2),
    size: str = Q(..., min_length=1),
    colour: str | None = None,
    dept: str | None = None,
    country: str | None = None,
    url: list[str] | None = Q(None),
    recheck: bool = False,
):
    s = Settings.from_env()
    s.recheck_blocked = recheck
    department = normalize_department(dept) if dept else normalize_department(product)
    q = Query(product, size, colour or None, country or s.country, department)

    async def events():
        async for ev in run(q, s, url):
            yield f"data: {json.dumps(ev)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
