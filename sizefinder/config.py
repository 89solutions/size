from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parent.parent


def env_file_candidates() -> list[Path]:
    """Where we look for settings: the current folder, then the project folder.

    `.env.txt` is accepted too, because Windows Notepad adds `.txt` and hides it.
    """
    out = []
    for d in (Path.cwd(), PROJECT_DIR):
        for name in (".env", ".env.txt"):
            p = d / name
            if p not in out:
                out.append(p)
    return out


def _load_dotenv(paths: list[Path] | None = None) -> None:
    """Minimal .env loader so the app works without python-dotenv."""
    for path in paths if paths is not None else env_file_candidates():
        if not path.is_file():
            continue
        # utf-8-sig drops the byte-order mark some Windows editors add
        for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = line.strip()
            if line.lower().startswith("export "):
                line = line[7:].strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'").strip()
            if v:
                os.environ.setdefault(k.strip().upper(), v)


@dataclass
class Settings:
    serpapi_key: str | None
    anthropic_enabled: bool
    llm_model: str
    country: str
    concurrency: int
    use_browser: str             # "auto" (use it if Playwright is installed), "on" or "off"
    timeout: float = 20.0
    immersive_lookups: int = 3   # how many Google Shopping products to expand into "all stores"
    recheck_blocked: bool = False  # ignore the remembered list of shops that refuse automated checks
    blocklist_path: Path | None = None  # None = ~/.sizefinder/blocked_shops.json

    @classmethod
    def from_env(cls) -> "Settings":
        _load_dotenv()
        return cls(
            serpapi_key=os.environ.get("SERPAPI_KEY") or None,
            anthropic_enabled=bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")),
            llm_model=os.environ.get("SIZEFINDER_LLM_MODEL", "claude-opus-5-5"),
            country=os.environ.get("SIZEFINDER_COUNTRY", "uk"),
            concurrency=int(os.environ.get("SIZEFINDER_CONCURRENCY", "8")),
            use_browser={"0": "off", "1": "on", "off": "off", "on": "on"}.get(
                os.environ.get("SIZEFINDER_BROWSER", "auto").strip().lower(), "auto"),
        )
