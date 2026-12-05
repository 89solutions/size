from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _load_dotenv(path: Path = Path(".env")) -> None:
    """Minimal .env loader so the app works without python-dotenv."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class Settings:
    serpapi_key: str | None
    anthropic_enabled: bool
    llm_model: str
    country: str
    concurrency: int
    use_browser: bool
    timeout: float = 20.0
    immersive_lookups: int = 3   # how many Google Shopping products to expand into "all stores"

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv()
        return cls(
            serpapi_key=os.environ.get("SERPAPI_KEY") or None,
            anthropic_enabled=bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")),
            llm_model=os.environ.get("SIZEFINDER_LLM_MODEL", "claude-opus-5-5"),
            country=os.environ.get("SIZEFINDER_COUNTRY", "uk"),
            concurrency=int(os.environ.get("SIZEFINDER_CONCURRENCY", "8")),
            use_browser=os.environ.get("SIZEFINDER_BROWSER", "0") == "1",
        )
